import asyncio
import shutil
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import (
    AbstractAsyncContextManager,
    AsyncExitStack,
    asynccontextmanager,
    nullcontext,
    suppress,
)
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from microsandbox import (
    Action,
    Destination,
    Network,
    NetworkPolicy,
    Protocol,
    Rule,
    Sandbox,
    SandboxNotFoundError,
    SandboxStatus,
    TlsConfig,
)

from ...application.publication import PublicationAuthorizationService
from ...application.workspace import (
    CommandOutput,
    OpenWorkspace,
    ReportCommandOutput,
    WorkspaceCommit,
)
from ...domain.publication import PublicationProposal, PublicationTarget, ReadProposal
from ...domain.run import RunId
from ...domain.session import Session, SessionId
from ...environment import Environment
from ...git import GitRepository, compare_trees, snapshot_worktree
from ...shell import Shell
from ...workspace import Workspace
from ..github import (
    GitHubProxy,
    InstallationToken,
    PreparedRepository,
    create_seed_bundle,
    missing_app,
    prepare_origin,
    push_bundle,
)
from . import _repository_files
from ._command_preview import command_preview
from ._github_bridge import SHELL_GITHUB_ENV, github_bridge, prepare_github_cli


def _sandbox_name(session_id: SessionId) -> str:
    return f"xi-session-{session_id.value}"


def _guest_network(hosts: tuple[str, ...]) -> Network:
    if not hosts:
        return Network.none()
    rules = tuple(
        Rule.allow(
            destination=Destination.domain(host), protocol=Protocol.TCP, port=443
        )
        for host in hosts
    )
    return Network(
        # Strict hostname rules need the HTTPS request authority.
        tls=TlsConfig(),
        policy=NetworkPolicy(
            default_ingress=Action.DENY,
            default_egress=Action.DENY,
            rules=(*Rule.allow_dns(), *rules),
        ),
    )


def _offline_shell(repository: str | None) -> AbstractAsyncContextManager[None]:
    return nullcontext()


async def _guest(
    env: Environment, argv: Sequence[str], *, cwd: str | None = None
) -> str:
    result = await env.execute(argv, cwd=cwd, timeout=300)
    if result.exit_code:
        raise RuntimeError(
            result.stderr.decode("utf-8", errors="replace").strip()
            or f"{argv[0]} failed."
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


@dataclass(frozen=True, slots=True)
class ActiveWorkspace(OpenWorkspace):
    environment: Environment
    repositories: dict[str, PreparedRepository]

    github: Callable[[str | None], AbstractAsyncContextManager[None]] | None = None

    def repository(self, slug: str) -> PreparedRepository:
        try:
            return self.repositories[slug.lower()]
        except KeyError as exc:
            raise ValueError(
                "Select a repository registered for this session."
            ) from exc

    async def execute_command(
        self,
        command: str,
        repository: str | None,
        *,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandOutput:
        path = (
            "/workspace"
            if repository is None
            else self.repository(repository).guest_path
        )
        relay = (
            self.github(repository.lower() if repository else None)
            if self.github
            else nullcontext()
        )
        async with relay, command_preview(report_output) as on_output:
            shell = Shell(
                self.environment, Workspace(path), timeout=120, on_output=on_output
            )
            result = await shell.execute(
                SHELL_GITHUB_ENV + command if self.github else command
            )
        return CommandOutput(result.exit_code, result.stdout, result.stderr)

    async def list_files(
        self, repository: str, pattern: str, offset: int, limit: int
    ) -> str:
        return await _repository_files.list_files(
            self.environment,
            self.repository(repository).guest_path,
            pattern,
            offset,
            limit,
        )

    async def project_instructions(self, repository: str, directory: str) -> str:
        return await _repository_files.project_instructions(
            self.environment, self.repository(repository).guest_path, directory
        )

    async def read_file(
        self, repository: str, path: str, start_line: int, line_count: int
    ) -> str:
        root = self.repository(repository).guest_path
        return await _repository_files.read_file(
            self.environment, root, path, start_line, line_count
        )

    async def search_files(
        self, repository: str, query: str, path: str, regex: bool, max_matches: int
    ) -> str:
        root = self.repository(repository).guest_path
        return await _repository_files.search_files(
            self.environment, root, query, path, regex, max_matches
        )

    async def apply_patch(self, repository: str, patch: str) -> str:
        root = self.repository(repository).guest_path
        return await _repository_files.apply_patch(self.environment, root, patch)

    async def commit_changes(self, repository: str, message: str) -> WorkspaceCommit:
        repo = self.repository(repository)
        return WorkspaceCommit(repo.source.slug, await self._commit(repo, message))

    async def _commit(self, repo: PreparedRepository, message: str) -> str:
        if not message.strip():
            raise ValueError("Enter a commit message.")
        current = await _guest(
            self.environment,
            ("git", "symbolic-ref", "--short", "HEAD"),
            cwd=repo.guest_path,
        )
        if current != repo.branch:
            raise ValueError(f"Switch to the session branch {repo.branch} first.")
        await _guest(self.environment, ("git", "add", "-A"), cwd=repo.guest_path)
        if await _guest(
            self.environment,
            ("git", "diff", "--cached", "--name-only"),
            cwd=repo.guest_path,
        ):
            await _guest(
                self.environment,
                (
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgSign=false",
                    "commit",
                    "-m",
                    message,
                ),
                cwd=repo.guest_path,
            )
        return await _guest(
            self.environment, ("git", "rev-parse", "HEAD"), cwd=repo.guest_path
        )

    async def publishable_commit(self, repo: PreparedRepository) -> str:
        ref = f"refs/heads/{repo.branch}"
        head = await _guest(
            self.environment,
            ("git", "rev-parse", f"{ref}^{{commit}}"),
            cwd=repo.guest_path,
        )
        if head == repo.base:
            raise ValueError("Commit changes before pushing.")
        return head

    async def push(self, repo: PreparedRepository, *, expected_commit: str) -> str:
        ref = f"refs/heads/{repo.branch}"
        guest_bundle = f"/tmp/xi-publish-{uuid4().hex}.bundle"
        if await self.publishable_commit(repo) != expected_commit:
            raise ValueError("The branch changed after publication was requested.")
        await _guest(
            self.environment,
            ("git", "bundle", "create", guest_bundle, f"{repo.base}..{ref}"),
            cwd=repo.guest_path,
        )
        try:
            with TemporaryDirectory(prefix="xi-publish-") as directory:
                bundle = Path(directory) / "changes.bundle"
                await self.environment.download(
                    guest_bundle, bundle, max_bytes=64 * 1024 * 1024
                )
                return await push_bundle(repo, bundle, expected_head=expected_commit)
        finally:
            with suppress(Exception):
                await _guest(self.environment, ("rm", "-f", "--", guest_bundle))

    async def snapshot(self, repo: PreparedRepository, *, run_start: bool) -> str:
        return await snapshot_worktree(
            self.environment,
            GitRepository(Workspace(repo.guest_path)),
            run_start=run_start,
        )

    async def diff(self, repo: PreparedRepository, before: str, after: str) -> str:
        return await compare_trees(
            self.environment, GitRepository(Workspace(repo.guest_path)), before, after
        )


class MicrosandboxWorkspaces:
    def __init__(
        self,
        root: Path,
        *,
        author_name: str,
        author_email: str,
        authorization: PublicationAuthorizationService | None = None,
        github_token: InstallationToken = missing_app,
    ) -> None:
        self._github_token = github_token
        self._authorization = authorization
        self._root = root
        self._author_name = author_name
        self._author_email = author_email
        self._attached: dict[RunId, ActiveWorkspace | None] = {}

    def attached(self, run_id: RunId) -> ActiveWorkspace:
        workspace = self._attached.get(run_id)
        if workspace is None:
            raise RuntimeError("This run has no active workspace.")
        return workspace

    @asynccontextmanager
    async def attach(
        self, run_id: RunId, session: Session
    ) -> AsyncGenerator[ActiveWorkspace]:
        if run_id in self._attached:
            raise RuntimeError("This run already has an active workspace.")
        self._attached[run_id] = None
        try:
            async with self.open(session, run_id=run_id) as workspace:
                self._attached[run_id] = workspace
                try:
                    yield workspace
                finally:
                    self._attached[run_id] = None
        finally:
            del self._attached[run_id]

    async def delete(self, session_id: SessionId) -> None:
        path = self._root / session_id.value
        if not path.exists():
            return
        try:
            handle = await Sandbox.get(_sandbox_name(session_id))
        except SandboxNotFoundError:
            pass
        else:
            self._check_identity(path, handle.id)
            await handle.destroy(force=True, timeout=30)
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, path)

    @asynccontextmanager
    async def open(
        self, session: Session, *, run_id: RunId | None = None
    ) -> AsyncGenerator[ActiveWorkspace]:
        path = self._root / session.id.value
        path.mkdir(parents=True, exist_ok=True)
        boot = asyncio.create_task(self._start(session, path))
        try:
            sandbox = await asyncio.shield(boot)
        except asyncio.CancelledError:
            # Native boot may still return an owned VM after cancellation.
            sandbox = await boot
            await sandbox.stop(timeout=30)
            raise

        env = Environment(sandbox)
        try:
            async with AsyncExitStack() as stack:
                authorize = None
                if self._authorization is not None and run_id is not None:
                    authorize = partial(
                        self._authorization.authorize, session.id, run_id
                    )
                repositories = await self._prepare(session, path, env, authorize)
                relay = None
                if authorize is not None and repositories:
                    client = await stack.enter_async_context(
                        httpx.AsyncClient(timeout=90)
                    )
                    proxy = GitHubProxy(
                        repositories, authorize, client, self._github_token
                    )
                    relay = (
                        partial(github_bridge, sandbox, env, proxy)
                        if await prepare_github_cli(env)
                        else _offline_shell
                    )
                    for repo in repositories.values():
                        for key, value in (
                            ("remote.origin.url", repo.source.url),
                            (
                                "remote.origin.fetch",
                                "+refs/heads/*:refs/remotes/origin/*",
                            ),
                            ("remote.origin.vcs", "xi"),
                            ("push.autoSetupRemote", "true"),
                        ):
                            await _guest(
                                env,
                                ("git", "config", "--replace-all", key, value),
                                cwd=repo.guest_path,
                            )
                yield ActiveWorkspace(env, repositories, relay)
        finally:
            # The native SDK may return a Future. Keep shutdown alive on cancellation.
            shutdown = asyncio.ensure_future(sandbox.stop(timeout=30))
            try:
                await asyncio.shield(shutdown)
            except asyncio.CancelledError:
                await shutdown
                raise

    async def _start(self, session: Session, path: Path) -> Sandbox:
        ref = path / "sandbox-id"
        if ref.exists():
            handle = await Sandbox.get(_sandbox_name(session.id))
            self._check_identity(path, handle.id)
            # Every normal run stops its VM. A live guest here can still have
            # commands from a worker that exited before its cleanup ran.
            if handle.status in {
                SandboxStatus.RUNNING,
                SandboxStatus.STARTING,
                SandboxStatus.PAUSED,
                SandboxStatus.DRAINING,
            }:
                return await handle.restart(timeout=30, detached=True)
            return await handle.connect_or_start(detached=True)

        sandbox = await Sandbox.connect_or_create(
            _sandbox_name(session.id),
            image=session.environment.image,
            memory=1024,
            cpus=2,
            network=_guest_network(session.environment.https_hosts),
            env=(
                {"PIP_CERT": "/.msb/tls/ca.pem", "UV_SYSTEM_CERTS": "true"}
                if session.environment.https_hosts
                else None
            ),
            detached=True,
        )
        try:
            identity = (await Sandbox.get(_sandbox_name(session.id))).id
            pending = path / "sandbox-id.pending"
            pending.write_text(identity, encoding="utf-8")
            pending.replace(ref)
        except BaseException:
            await sandbox.stop(timeout=30)
            raise
        return sandbox

    @staticmethod
    def _check_identity(path: Path, actual: str) -> None:
        ref = path / "sandbox-id"
        if ref.exists() and actual != ref.read_text(encoding="utf-8"):
            raise RuntimeError("The named sandbox was replaced outside xi.")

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
                await _guest(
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
        await _guest(env, ("rm", "-rf", "--", repo.guest_path))
        await _guest(env, ("mkdir", "-p", "--", guest_parent))
        try:
            with TemporaryDirectory(prefix="xi-seed-") as directory:
                bundle = Path(directory) / "seed.bundle"
                await create_seed_bundle(repo, bundle)
                await env.copy_from_host(bundle, guest_bundle)
            await _guest(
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
            await _guest(
                env,
                ("git", "remote", "set-url", "origin", repo.source.url),
                cwd=repo.guest_path,
            )
            await _guest(env, ("git", "switch", "-c", repo.branch), cwd=repo.guest_path)
            await _guest(
                env,
                ("git", "config", "user.name", self._author_name),
                cwd=repo.guest_path,
            )
            await _guest(
                env,
                ("git", "config", "user.email", self._author_email),
                cwd=repo.guest_path,
            )
        finally:
            with suppress(Exception):
                await _guest(env, ("rm", "-f", "--", guest_bundle))
