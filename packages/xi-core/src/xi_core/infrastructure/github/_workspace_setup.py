import asyncio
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

from ...application.publication import PublicationAuthorizationService
from ...domain.environment import RepositorySource
from ...domain.publication import PublicationProposal, PublicationTarget, ReadProposal
from ...domain.run import RunId
from ...domain.session import Session
from ...environment import Environment
from ._app import InstallationToken, missing_app
from ._bridge import github_bridge, offline_command, prepare_github_cli
from ._proxy import GitHubProxy
from ._repositories import (
    PreparedRepository,
    create_seed_bundle,
    prepare_origin,
)
from ._source import remote_url
from ._workspace import GitWorkspace, PrepareCommand, plain_command, run_guest_command


class GitHubWorkspaceSetup:
    def __init__(
        self,
        *,
        author_name: str,
        author_email: str,
        authorization: PublicationAuthorizationService | None = None,
        github_token: InstallationToken = missing_app,
    ) -> None:
        self._github_token = github_token
        self._authorization = authorization
        self._author_name = author_name
        self._author_email = author_email

    @asynccontextmanager
    async def open(
        self, env: Environment, path: Path, session: Session, run_id: RunId | None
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
            if authorize is not None and sources:
                await run_guest_command(env, ("mkdir", "-p", "/workspace"))
                client = await stack.enter_async_context(httpx.AsyncClient(timeout=90))
                proxy = GitHubProxy(sources, authorize, client, self._github_token)
                shell_command = (
                    partial(github_bridge, env, proxy)
                    if await prepare_github_cli(env)
                    else offline_command
                )

            lock = asyncio.Lock()

            async def prepare(slug: str) -> PreparedRepository | None:
                source = sources.get(slug)
                if source is None:
                    raise ValueError("Select a repository registered for this session.")
                async with lock:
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
        env: Environment,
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
                ("remote.origin.url", remote_url(repo.source)),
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
        self, env: Environment, repo: PreparedRepository, directory: Path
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
                await create_seed_bundle(repo, bundle)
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
                ("git", "remote", "set-url", "origin", remote_url(repo.source)),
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
