from pathlib import Path
from tempfile import TemporaryDirectory

from xi_git import run_host_git

from ._app import InstallationToken
from ._credentials import git_credentials
from ._source import remote_url


async def clone_bare(
    repository: str, destination: Path, token: InstallationToken
) -> None:
    directory = destination.parent
    with TemporaryDirectory(prefix="xi-fetch-", dir=directory) as scratch:
        clone = Path(scratch) / "origin.git"
        await run_host_git(
            "-c",
            "protocol.allow=never",
            "-c",
            "protocol.https.allow=always",
            "clone",
            "--bare",
            "--no-tags",
            "--template=",
            "--",
            remote_url(repository),
            str(clone),
            extra_env=git_credentials(
                remote_url(repository), await token((repository,), "read")
            ),
        )
        clone.rename(destination)


async def remote_head(
    repository: str, branch: str, token: InstallationToken
) -> str | None:
    ref = f"refs/heads/{branch}"
    output = await run_host_git(
        "ls-remote",
        "--refs",
        "--",
        remote_url(repository),
        ref,
        operation="Read GitHub branch",
        extra_env=git_credentials(
            remote_url(repository), await token((repository,), "read")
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


async def push_commit(
    origin: Path, repository: str, branch: str, token: InstallationToken, sha: str
) -> None:
    ref = f"refs/heads/{branch}"
    await run_host_git(
        "-C",
        str(origin),
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.https.allow=always",
        "push",
        "--porcelain",
        "--",
        remote_url(repository),
        f"{sha}:{ref}",
        operation="Push GitHub branch",
        extra_env=git_credentials(
            remote_url(repository), await token((repository,), "push")
        ),
    )
