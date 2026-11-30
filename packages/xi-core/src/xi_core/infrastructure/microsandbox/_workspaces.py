import asyncio
import json
import shutil
from collections.abc import AsyncGenerator, Callable
from contextlib import (
    AbstractAsyncContextManager,
    asynccontextmanager,
    suppress,
)
from pathlib import Path
from typing import Generic, TypeVar
from uuid import uuid4

from microsandbox import (
    Action,
    Destination,
    Network,
    NetworkPolicy,
    Protocol,
    Rule,
    Sandbox,
    SandboxHandle,
    SandboxNotFoundError,
    SandboxStatus,
    TlsConfig,
)

from ...domain.run import RunId
from ...domain.session import Session, SessionId
from ...environment import Environment
from ._session_disk import preserve_disk, session_disk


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


_LIVE = {
    SandboxStatus.RUNNING,
    SandboxStatus.STARTING,
    SandboxStatus.PAUSED,
    SandboxStatus.DRAINING,
}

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
        name, identity, _ = self._state(path, session_id, ())
        handle = await self._handle(name, identity)
        if handle is not None:
            await handle.destroy(force=True, timeout=30)
        await self._retire_original(path, session_id)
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
        hosts = session.https_hosts
        name, identity, applied = self._state(
            path, session.id, session.environment.https_hosts
        )
        handle = await self._handle(name, identity)
        external = (path / "disk").exists()
        if set(hosts) != set(applied) or (
            external and name == _sandbox_name(session.id)
        ):
            if handle is not None:
                if handle.status in _LIVE:
                    await handle.stop(timeout=30)
                if not external:
                    await preserve_disk(name, handle.id, path)
                    external = True
                if name != _sandbox_name(session.id):
                    await handle.destroy(force=True, timeout=30)
            elif identity and not external:
                raise RuntimeError("The session sandbox is missing.")
            # Use a unique pending name so a retry can adopt exactly this creation.
            if external:
                name = f"{_sandbox_name(session.id)}-{uuid4().hex}"
            identity = None
            self._record(path, name, None, hosts)
            handle = None

        if handle is not None:
            if external:
                await self._retire_original(path, session.id)
            if identity is None:
                self._record(path, name, handle.id, hosts)
            if handle.status in _LIVE:
                return await handle.restart(timeout=30, detached=True)
            return await handle.connect_or_start(detached=True)
        if identity and not external:
            raise RuntimeError("The session sandbox is missing.")

        self._record(path, name, None, hosts)
        sandbox = await Sandbox.connect_or_create(
            name,
            image=session_disk(path) if external else session.environment.image,
            memory=1024,
            cpus=2,
            network=_guest_network(hosts),
            env=self._https_environment("/.msb/tls/ca.pem")
            if hosts and self._https_environment
            else None,
            detached=True,
        )
        try:
            self._record(path, name, (await Sandbox.get(name)).id, hosts)
            if external:
                await self._retire_original(path, session.id)
        except BaseException:
            await sandbox.stop(timeout=30)
            raise
        return sandbox

    async def _retire_original(self, path: Path, session_id: SessionId) -> None:
        marker = path / "disk" / "original-id"
        if marker.exists():
            source = await self._handle(_sandbox_name(session_id), marker.read_text())
            if source is not None:
                await source.destroy(force=True, timeout=30)
            marker.unlink()

    @staticmethod
    def _state(
        path: Path, session_id: SessionId, inherited: tuple[str, ...]
    ) -> tuple[str, str | None, tuple[str, ...]]:
        record = path / "boot.json"
        if record.exists():
            name, identity, hosts = json.loads(record.read_text())
            return name, identity, tuple(hosts)
        legacy = path / "sandbox-id"
        return (
            _sandbox_name(session_id),
            legacy.read_text() if legacy.exists() else None,
            inherited,
        )

    @staticmethod
    def _record(
        path: Path, name: str, identity: str | None, hosts: tuple[str, ...]
    ) -> None:
        pending = path / "boot.pending"
        pending.write_text(json.dumps([name, identity, hosts]))
        pending.replace(path / "boot.json")

    @staticmethod
    async def _handle(name: str, identity: str | None) -> SandboxHandle | None:
        try:
            handle = await Sandbox.get(name)
        except SandboxNotFoundError:
            return None
        if identity and handle.id != identity:
            raise RuntimeError("The named sandbox was replaced outside xi.")
        return handle
