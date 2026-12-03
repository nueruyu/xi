from pathlib import Path

from .host import git_host

_RECEIVED_REF = "refs/xi/received"


async def create_seed_bundle(origin: Path, bundle: Path) -> None:
    await git_host("-C", str(origin), "bundle", "create", str(bundle), "--branches")


async def import_bundle_commit(
    origin: Path, bundle: Path, *, ref: str, base: str, expected_head: str
) -> str:
    await git_host("-C", str(origin), "bundle", "verify", str(bundle))
    await git_host(
        "-C",
        str(origin),
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.file.allow=always",
        "fetch",
        "--no-tags",
        "--",
        str(bundle),
        f"+{ref}:{_RECEIVED_REF}",
    )
    await git_host(
        "-C", str(origin), "merge-base", "--is-ancestor", base, _RECEIVED_REF
    )
    sha = await git_host("-C", str(origin), "rev-parse", f"{_RECEIVED_REF}^{{commit}}")
    if sha != expected_head:
        raise ValueError("The bundle does not match the selected commit.")
    return sha
