import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from ...domain.environment import RepositorySource
from ...domain.session import session_branch_name
from ...git import is_full_object_id
from ._app import InstallationToken, missing_app
from ._git import git_credentials, git_host, host_command
from ._source import remote_url


@dataclass(frozen=True, slots=True)
class PreparedRepository:
    source: RepositorySource
    origin: Path
    base: str
    base_branch: str
    branch: str
    guest_path: str
    token: InstallationToken = missing_app


async def prepare_origin(
    source: RepositorySource,
    directory: Path,
    session_id: str,
    token: InstallationToken = missing_app,
) -> PreparedRepository:
    directory.mkdir(parents=True, exist_ok=True)
    origin = directory / "origin.git"
    if not origin.exists():
        with TemporaryDirectory(prefix="xi-fetch-", dir=directory) as scratch:
            clone = Path(scratch) / "origin.git"
            await git_host(
                "-c",
                "protocol.allow=never",
                "-c",
                "protocol.https.allow=always",
                "clone",
                "--bare",
                "--no-tags",
                "--template=",
                "--",
                remote_url(source),
                str(clone),
                extra_env=git_credentials(
                    remote_url(source), await token((source.slug,), "read")
                ),
            )
            clone.rename(origin)
    head = await git_host("-C", str(origin), "symbolic-ref", "HEAD")
    if not head.startswith("refs/heads/"):
        raise RuntimeError("The GitHub repository has no default branch.")
    base = await git_host("-C", str(origin), "rev-parse", f"{head}^{{commit}}")
    if not is_full_object_id(base):
        raise RuntimeError("The default branch did not resolve to a commit.")
    return PreparedRepository(
        source,
        origin,
        base,
        head.removeprefix("refs/heads/"),
        session_branch_name(session_id),
        f"/workspace/{source.slug}",
        token,
    )


async def create_seed_bundle(repo: PreparedRepository, bundle: Path) -> None:
    await git_host(
        "-C",
        str(repo.origin),
        "bundle",
        "create",
        str(bundle),
        "--branches",
    )


async def push_bundle(
    repo: PreparedRepository, bundle: Path, *, expected_head: str
) -> str:
    ref = f"refs/heads/{repo.branch}"
    received_ref = "refs/xi/received"
    await git_host("-C", str(repo.origin), "bundle", "verify", str(bundle))
    await git_host(
        "-C",
        str(repo.origin),
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.file.allow=always",
        "fetch",
        "--no-tags",
        "--",
        str(bundle),
        f"+{ref}:{received_ref}",
    )
    await git_host(
        "-C", str(repo.origin), "merge-base", "--is-ancestor", repo.base, received_ref
    )
    sha = await git_host(
        "-C", str(repo.origin), "rev-parse", f"{received_ref}^{{commit}}"
    )
    if sha != expected_head:
        raise ValueError("The bundle does not match the selected commit.")
    if sha == repo.base:
        raise ValueError("Commit changes before pushing.")
    await push_commit(repo, sha)
    return sha


async def remote_head(repo: PreparedRepository) -> str | None:
    ref = f"refs/heads/{repo.branch}"
    output = await git_host(
        "ls-remote",
        "--refs",
        "--",
        remote_url(repo.source),
        ref,
        extra_env=git_credentials(
            remote_url(repo.source), await repo.token((repo.source.slug,), "read")
        ),
    )
    return next(
        (
            line.split("\t")[0]
            for line in output.splitlines()
            if line.endswith("\t" + ref)
        ),
        None,
    )


async def push_commit(repo: PreparedRepository, sha: str) -> None:
    ref = f"refs/heads/{repo.branch}"
    await git_host(
        "-C",
        str(repo.origin),
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.https.allow=always",
        "push",
        "--",
        remote_url(repo.source),
        f"{sha}:{ref}",
        extra_env=git_credentials(
            remote_url(repo.source), await repo.token((repo.source.slug,), "push")
        ),
    )


@dataclass(frozen=True, slots=True)
class GitHubPullRequest:
    url: str
    title: str


class GitHubPullRequests:
    async def create(
        self, repo: PreparedRepository, title: str, body: str
    ) -> GitHubPullRequest:
        if not title.strip():
            raise ValueError("A pull request title is required.")
        args = (
            "--repo",
            repo.source.slug,
            "--head",
            repo.branch,
            "--base",
            repo.base_branch,
        )
        existing = await host_command(
            "gh",
            "pr",
            "list",
            *args,
            "--state",
            "open",
            "--json",
            "url,title",
            extra_env={
                "GH_TOKEN": await repo.token((repo.source.slug,), "read"),
                "GH_HOST": "github.com",
            },
        )
        matches = cast(list[dict[str, str]], json.loads(existing))
        if matches:
            return GitHubPullRequest(matches[0]["url"], matches[0]["title"])
        url = await host_command(
            "gh",
            "pr",
            "create",
            *args,
            f"--title={title.strip()}",
            f"--body={body}",
            extra_env={
                "GH_TOKEN": await repo.token((repo.source.slug,), "pull_request"),
                "GH_HOST": "github.com",
            },
        )
        return GitHubPullRequest(url, title.strip())
