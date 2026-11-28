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
            repositories = await self._prepare(session, path, env, authorize)
            shell_command: PrepareCommand = plain_command
            if authorize is not None and repositories:
                client = await stack.enter_async_context(httpx.AsyncClient(timeout=90))
                proxy = GitHubProxy(repositories, authorize, client, self._github_token)
                shell_command = (
                    partial(github_bridge, env, proxy)
                    if await prepare_github_cli(env)
                    else offline_command
                )
                for repo in repositories.values():
                    for key, value in (
                        ("remote.origin.url", remote_url(repo.source)),
                        (
                            "remote.origin.fetch",
                            "+refs/heads/*:refs/remotes/origin/*",
                        ),
                        ("remote.origin.vcs", "xi"),
                        ("push.autoSetupRemote", "true"),
                    ):
                        await run_guest_command(
                            env,
                            ("git", "config", "--replace-all", key, value),
                            cwd=repo.guest_path,
                        )
            yield GitWorkspace(env, repositories, shell_command)

    async def _prepare(
        self,
        session: Session,
        path: Path,
        env: Environment,
        authorize: Callable[[PublicationProposal], Awaitable[bool]] | None = None,
    ) -> dict[str, PreparedRepository]:
        repos: dict[str, PreparedRepository] = {}
        for source in session.environment.repositories:
            directory = path / "repositories" / source.slug
            if authorize is not None and (
                not (directory / "ready").exists()
                or not (directory / "origin.git").exists()
            ):
                if not await authorize(
                    ReadProposal(PublicationTarget(source.slug, ""))
                ):
                    continue
            repo = await prepare_origin(
                source, directory, session.id.value, self._github_token
            )
            ready = directory / "ready"
            if ready.exists():
                await run_guest_command(
                    env,
                    ("git", "cat-file", "-e", f"{repo.base}^{{commit}}"),
                    cwd=repo.guest_path,
                )
            else:
                await self._clone(env, repo)
                ready.touch()
            repos[source.slug] = repo
        return repos

    async def _clone(self, env: Environment, repo: PreparedRepository) -> None:
        guest_bundle = f"/tmp/xi-seed-{uuid4().hex}.bundle"
        guest_parent = repo.guest_path.rsplit("/", 1)[0]
        # No agent has used an unfinished checkout. Retry a partial preparation in place.
        await run_guest_command(env, ("rm", "-rf", "--", repo.guest_path))
        await run_guest_command(env, ("mkdir", "-p", "--", guest_parent))
        try:
            with TemporaryDirectory(prefix="xi-seed-") as directory:
                bundle = Path(directory) / "seed.bundle"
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
                    repo.guest_path,
                ),
            )
            await run_guest_command(
                env,
                ("git", "remote", "set-url", "origin", remote_url(repo.source)),
                cwd=repo.guest_path,
            )
            await run_guest_command(
                env, ("git", "switch", "-c", repo.branch), cwd=repo.guest_path
            )
            await run_guest_command(
                env,
                ("git", "config", "user.name", self._author_name),
                cwd=repo.guest_path,
            )
            await run_guest_command(
                env,
                ("git", "config", "user.email", self._author_email),
                cwd=repo.guest_path,
            )
        finally:
            with suppress(Exception):
                await run_guest_command(env, ("rm", "-f", "--", guest_bundle))
