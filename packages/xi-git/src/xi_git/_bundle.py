from pathlib import Path

from ._host import run_host_git


async def create_seed_bundle(origin: Path, bundle: Path) -> None:
    await run_host_git("-C", str(origin), "bundle", "create", str(bundle), "--branches")
