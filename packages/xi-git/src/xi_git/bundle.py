from pathlib import Path

from .host import git_host


async def create_seed_bundle(origin: Path, bundle: Path) -> None:
    await git_host("-C", str(origin), "bundle", "create", str(bundle), "--branches")


async def import_bundle_commit(
    origin: Path, bundle: Path, *, ref: str, base: str, expected_head: str
) -> str:
    received_ref = "refs/xi/received"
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
        f"+{ref}:{received_ref}",
    )
    await git_host("-C", str(origin), "merge-base", "--is-ancestor", base, received_ref)
    sha = await git_host("-C", str(origin), "rev-parse", f"{received_ref}^{{commit}}")
    if sha != expected_head:
        raise ValueError("The bundle does not match the selected commit.")
    return sha
