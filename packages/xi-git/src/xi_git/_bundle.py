from pathlib import Path

from ._host import run_host_git

_RECEIVED_REF = "refs/xi/received"


async def create_seed_bundle(origin: Path, bundle: Path) -> None:
    await run_host_git("-C", str(origin), "bundle", "create", str(bundle), "--branches")


async def import_bundle_commit(
    origin: Path, bundle: Path, *, ref: str, base: str, expected_head: str
) -> str:
    await run_host_git(
        "-C",
        str(origin),
        "bundle",
        "verify",
        str(bundle),
        operation="Verify Git bundle",
    )
    await run_host_git(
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
        operation="Import Git bundle",
    )
    await run_host_git(
        "-C",
        str(origin),
        "merge-base",
        "--is-ancestor",
        base,
        _RECEIVED_REF,
        operation="Check imported commit ancestry",
    )
    sha = await run_host_git(
        "-C",
        str(origin),
        "rev-parse",
        f"{_RECEIVED_REF}^{{commit}}",
        operation="Resolve imported commit",
    )
    if sha != expected_head:
        raise ValueError("The bundle does not match the selected commit.")
    return sha
