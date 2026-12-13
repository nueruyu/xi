from dataclasses import dataclass
from pathlib import Path

from xi_git import is_full_object_id, run_host_git
from xi_github import InstallationToken, clone_bare, missing_app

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
    head = await run_host_git("-C", str(origin), "symbolic-ref", "HEAD")
    if not head.startswith("refs/heads/"):
        raise RuntimeError("The GitHub repository has no default branch.")
    base = await run_host_git("-C", str(origin), "rev-parse", f"{head}^{{commit}}")
    if not is_full_object_id(base):
        raise RuntimeError("The default branch did not resolve to a commit.")
    return PreparedRepository(
        source,
        origin,
        base,
        head.removeprefix("refs/heads/"),
        session_branch_name(session_id),
        f"{WORKSPACE_ROOT}/{source.slug}",
    )
