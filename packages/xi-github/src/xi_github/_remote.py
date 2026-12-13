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
