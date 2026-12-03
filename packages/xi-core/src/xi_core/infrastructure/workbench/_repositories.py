from dataclasses import dataclass
from pathlib import Path

from xi_git.bundle import import_bundle_commit
from xi_git.host import git_host
from xi_git.repository import is_full_object_id
from xi_github import InstallationToken, missing_app
from xi_github.remote import clone_bare
from xi_github.remote import push_commit as push_remote_commit
from xi_github.remote import remote_head as read_remote_head

from ...domain.environment import RepositorySource
from ...domain.session import session_branch_name
from ._paths import WORKSPACE_ROOT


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
        await clone_bare(source.slug, origin, token)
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
        f"{WORKSPACE_ROOT}/{source.slug}",
        token,
    )


async def push_bundle(
    repo: PreparedRepository, bundle: Path, *, expected_head: str
) -> str:
    sha = await import_bundle_commit(
        repo.origin,
        bundle,
        ref=f"refs/heads/{repo.branch}",
        base=repo.base,
        expected_head=expected_head,
    )
    if sha == repo.base:
        raise ValueError("Commit changes before pushing.")
    await push_commit(repo, sha)
    return sha


async def remote_head(repo: PreparedRepository) -> str | None:
    return await read_remote_head(repo.source.slug, repo.branch, repo.token)


async def push_commit(repo: PreparedRepository, sha: str) -> None:
    await push_remote_commit(
        repo.origin, repo.source.slug, repo.branch, repo.token, sha
    )
