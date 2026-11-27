import asyncio
import shutil
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from microsandbox import Network, Sandbox, SandboxNotFoundError

from ...application.sessions import SessionWorkspaces
from ...domain.session import Session
from ...environment import Environment
from ...git import GitRepository, collect_diff
from ...workspace import Workspace
from ..github import PreparedRepository, create_seed_bundle, prepare_origin, push_bundle


def _sandbox_name(session: Session) -> str:
    return f"xi-session-{session.id.value}"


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
class ActiveWorkspace:
    environment: Environment
    repositories: dict[str, PreparedRepository]

    def repository(self, slug: str) -> PreparedRepository:
        try:
            return self.repositories[slug.lower()]
        except KeyError as exc:
            raise ValueError(
                "Select a repository registered for this session."
            ) from exc

    async def commit(self, slug: str, message: str) -> str:
        repo = self.repository(slug)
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

    async def push(self, slug: str) -> str:
        repo = self.repository(slug)
        ref = f"refs/heads/{repo.branch}"
        guest_bundle = f"/tmp/xi-publish-{uuid4().hex}.bundle"
        head = await _guest(
            self.environment,
            ("git", "rev-parse", f"{ref}^{{commit}}"),
            cwd=repo.guest_path,
        )
        if head == repo.base:
            raise ValueError("Commit changes before pushing.")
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
                return await push_bundle(repo, bundle, expected_head=head)
        finally:
            with suppress(Exception):
                await _guest(self.environment, ("rm", "-f", "--", guest_bundle))

    async def diff(self, repo: PreparedRepository) -> str:
        patch = await collect_diff(
            self.environment,
            GitRepository(Workspace(repo.guest_path)),
            base_commit=repo.base,
        )
        return patch.decode("utf-8", errors="replace")


class MicrosandboxWorkspaces(SessionWorkspaces):
    def __init__(self, root: Path, *, author_name: str, author_email: str) -> None:
        self._root = root
        self._author_name = author_name
        self._author_email = author_email

    async def delete(self, session: Session) -> None:
        path = self._root / session.id.value
        if not path.exists():
            return
        try:
            handle = await Sandbox.get(_sandbox_name(session))
        except SandboxNotFoundError:
            pass
        else:
            self._check_identity(path, handle.id)
            await handle.destroy(force=True, timeout=30)
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, path)

    @asynccontextmanager
    async def open(self, session: Session) -> AsyncGenerator[ActiveWorkspace]:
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
            repositories = await self._prepare(session, path, env)
            yield ActiveWorkspace(env, repositories)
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
            handle = await Sandbox.get(_sandbox_name(session))
            self._check_identity(path, handle.id)
            return await handle.connect_or_start(detached=True)

        sandbox = await Sandbox.connect_or_create(
            _sandbox_name(session),
            image=session.environment.image,
            memory=1024,
            cpus=2,
            network=Network.none(),
            detached=True,
        )
        try:
            identity = (await Sandbox.get(_sandbox_name(session))).id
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
        self, session: Session, path: Path, env: Environment
    ) -> dict[str, PreparedRepository]:
        repos: dict[str, PreparedRepository] = {}
        for source in session.environment.repositories:
            directory = path / "repositories" / source.slug
            repo = await prepare_origin(source, directory, session.id.value)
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
                env, ("git", "remote", "remove", "origin"), cwd=repo.guest_path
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
