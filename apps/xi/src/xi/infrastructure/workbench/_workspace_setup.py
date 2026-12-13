from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
    suppress,
)
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from xi_git import create_seed_bundle
from xi_github import (
    GIT_SERVICE,
    GITHUB_API_SERVICE,
    CreatedBranch,
    CreatedTarget,
    GitHubProxy,
    InstallationToken,
    RepositoryOperation,
    missing_app,
    remote_url,
)
from xi_sandbox import Sandbox
from xi_sandbox.guest_bridge import Handler

from ...application.publication import (
    ManagedTargetService,
    PublicationAuthorizationService,
)
from ...domain.environment import RepositorySource
from ...domain.environment_config import WebResearchPolicy
from ...domain.publication import (
    PublicationProposal,
    PublicationTarget,
    ReadProposal,
)
from ...domain.run import RunId
from ...domain.session import ManagedBranch, ManagedPullRequest, Session
from ..xic import XIC_SERVICE
from ._github_bridge import GitHubBridge, prepare_github_cli, publication_proposal
from ._guest_tools import open_guest_tools
from ._repositories import PreparedRepository, prepare_origin
from ._workspace import GitWorkspace, PrepareCommand, plain_command, run_guest_command

_GITHUB_PROXY_TIMEOUT_SECONDS = 90


class WorkbenchSetup:
    def __init__(
        self,
        *,
        author_name: str,
        author_email: str,
        authorization: PublicationAuthorizationService | None = None,
        managed_targets: ManagedTargetService | None = None,
        xic: Callable[[RunId, WebResearchPolicy], Handler] | None = None,
        github_token: InstallationToken = missing_app,
    ) -> None:
        self._xic = xic
        self._github_token = github_token
        self._authorization = authorization
        self._managed_targets = managed_targets
        self._author_name = author_name
        self._author_email = author_email

    @asynccontextmanager
    async def open(
        self, env: Sandbox, path: Path, session: Session, run_id: RunId | None
    ) -> AsyncGenerator[GitWorkspace]:
        async with AsyncExitStack() as stack:
            authorize = None
            if self._authorization is not None and run_id is not None:
                authorize = partial(self._authorization.authorize, session.id, run_id)
            sources = {
                source.slug: source for source in session.environment.repositories
            }
            repositories: dict[str, PreparedRepository] = {}
            shell_command: PrepareCommand = plain_command
            handlers: dict[str, Handler] = {}
            if authorize is not None and sources:
                approve = authorize
                client = await stack.enter_async_context(
                    httpx.AsyncClient(timeout=_GITHUB_PROXY_TIMEOUT_SECONDS)
                )

                async def authorize_operation(operation: RepositoryOperation) -> bool:
                    return await approve(publication_proposal(operation))

                async def record_created(target: CreatedTarget) -> None:
                    if self._managed_targets is not None:
                        managed = (
                            ManagedBranch(target.repository, target.branch)
                            if isinstance(target, CreatedBranch)
                            else ManagedPullRequest(target.repository, target.number)
                        )
                        await self._managed_targets.set(
                            session.id, managed, managed=True
                        )

                github = GitHubBridge(
                    GitHubProxy(
                        sources,
                        authorize_operation,
                        client,
                        self._github_token,
                        on_created=record_created
                        if self._managed_targets is not None
                        else None,
                    )
                )
                handlers.update(
                    {GITHUB_API_SERVICE: github.handle, GIT_SERVICE: github.handle}
                )
            if run_id is not None and self._xic is not None:
                handlers[XIC_SERVICE] = self._xic(run_id, session.web_research)
            if handlers:
                bridge = await stack.enter_async_context(
                    open_guest_tools(env, handlers)
                )
                if GITHUB_API_SERVICE in handlers:
                    await prepare_github_cli(env)
                shell_command = bridge.command

            async def prepare(slug: str) -> PreparedRepository | None:
                source = sources.get(slug)
                if source is None:
                    raise ValueError("Select a repository registered for this session.")
                if slug in repositories:
                    return repositories[slug]
                directory = path / "repositories" / slug
                repo = await self._prepare(
                    env,
                    source,
                    session.id.value,
                    directory,
                    authorize,
                )
                if repo is not None:
                    repositories[slug] = repo
                return repo

            for slug in sources:
                await prepare(slug)
            yield GitWorkspace(env, repositories, shell_command, prepare)

    async def _prepare(
        self,
        env: Sandbox,
        source: RepositorySource,
        session_id: str,
        directory: Path,
        authorize: Callable[[PublicationProposal], Awaitable[bool]] | None,
    ) -> PreparedRepository | None:
        ready = directory / "ready"
        if authorize is not None and (
            not ready.exists() or not (directory / "origin.git").exists()
        ):
            if not await authorize(ReadProposal(PublicationTarget(source.slug, ""))):
                return None
        repo = await prepare_origin(source, directory, session_id, self._github_token)
        if ready.exists():
            await run_guest_command(
                env,
                ("git", "cat-file", "-e", f"{repo.base}^{{commit}}"),
                cwd=repo.guest_path,
            )
        else:
            await self._clone(env, repo, directory)
            ready.touch()
        if authorize is not None:
            for key, value in (
                ("remote.origin.url", remote_url(repo.source.slug)),
                ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
                ("remote.origin.vcs", "xi"),
                ("push.autoSetupRemote", "true"),
            ):
                await run_guest_command(
                    env,
                    ("git", "config", "--replace-all", key, value),
                    cwd=repo.guest_path,
                )
        return repo

    async def _clone(
        self, env: Sandbox, repo: PreparedRepository, directory: Path
    ) -> None:
        # A run may already have created files under the intended checkout path.
        # Build beside it and publish only the completed directory.
        receipt = directory / "seed-id"
        if receipt.exists():
            seed = receipt.read_text(encoding="ascii")
            installed = await env.execute(
                ("git", "-C", repo.guest_path, "config", "--local", "--get", "xi.seed")
            )
            if installed.exit_code == 0 and installed.stdout.strip() == seed.encode():
                return
        else:
            seed = uuid4().hex
            receipt.write_text(seed, encoding="ascii")
        parent = repo.guest_path.rsplit("/", 1)[0]
        staging = f"{parent}/.xi-seed-{seed}"
        guest_bundle = f"/tmp/xi-seed-{seed}.bundle"
        await run_guest_command(env, ("mkdir", "-p", "--", parent))
        await run_guest_command(env, ("rm", "-rf", "--", staging))
        try:
            with TemporaryDirectory(prefix="xi-seed-") as scratch:
                bundle = Path(scratch) / "seed.bundle"
                await create_seed_bundle(repo.origin, bundle)
                await env.copy_from_host(bundle, guest_bundle)
            await run_guest_command(
                env,
                (
                    "git",
                    "-c",
                    "protocol.file.allow=always",
                    "clone",
                    "--branch",
                    repo.base_branch,
                    "--",
                    guest_bundle,
                    staging,
                ),
            )
            await run_guest_command(
                env,
                ("git", "remote", "set-url", "origin", remote_url(repo.source.slug)),
                cwd=staging,
            )
            await run_guest_command(
                env, ("git", "switch", "-c", repo.branch), cwd=staging
            )
            await run_guest_command(
                env,
                ("git", "config", "user.name", self._author_name),
                cwd=staging,
            )
            await run_guest_command(
                env,
                ("git", "config", "user.email", self._author_email),
                cwd=staging,
            )
            await run_guest_command(
                env, ("git", "config", "xi.seed", seed), cwd=staging
            )
            await run_guest_command(env, ("mv", "-T", "--", staging, repo.guest_path))
        finally:
            with suppress(Exception):
                await run_guest_command(env, ("rm", "-rf", "--", staging))
            with suppress(Exception):
                await run_guest_command(env, ("rm", "-f", "--", guest_bundle))
