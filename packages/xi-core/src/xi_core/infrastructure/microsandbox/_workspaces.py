import asyncio
import shutil
from collections.abc import AsyncGenerator, Callable
from contextlib import (
    AbstractAsyncContextManager,
    asynccontextmanager,
    suppress,
)
from pathlib import Path
from typing import Generic, TypeVar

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

from ...domain.run import RunId
from ...domain.session import Session, SessionId
from ...environment import Environment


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


T = TypeVar("T")


class MicrosandboxWorkspaces(Generic[T]):
    def __init__(
        self,
        root: Path,
        prepare: Callable[
            [Environment, Path, Session, RunId | None], AbstractAsyncContextManager[T]
        ],
        *,
        https_environment: Callable[[str], dict[str, str]] | None = None,
    ) -> None:
        self._root = root
        self._prepare = prepare
        self._https_environment = https_environment
        self._attached: dict[RunId, T] = {}
        self._reserved: set[RunId] = set()

    def attached(self, run_id: RunId) -> T:
        try:
            return self._attached[run_id]
        except KeyError as error:
            raise RuntimeError("This run has no active workspace.") from error

    @asynccontextmanager
    async def attach(self, run_id: RunId, session: Session) -> AsyncGenerator[T]:
        if run_id in self._reserved:
            raise RuntimeError("This run already has an active workspace.")
        self._reserved.add(run_id)
        try:
            async with self.open(session, run_id=run_id) as workspace:
                self._attached[run_id] = workspace
                try:
                    yield workspace
                finally:
                    del self._attached[run_id]
        finally:
            self._reserved.remove(run_id)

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
    ) -> AsyncGenerator[T]:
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

        try:
            async with self._prepare(
                Environment(sandbox), path, session, run_id
            ) as workspace:
                yield workspace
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
                self._https_environment("/.msb/tls/ca.pem")
                if session.environment.https_hosts
                and self._https_environment is not None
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
