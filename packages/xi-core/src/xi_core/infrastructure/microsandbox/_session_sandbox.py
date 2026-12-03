import asyncio
import hashlib
import os
import shutil
import stat
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from tempfile import gettempdir
from uuid import uuid4

from microsandbox import Sandbox, SandboxHandle, SandboxNotFoundError, SandboxStatus

from ...domain.session import Session, SessionId
from ._boot_record import BootRecord
from ._network import guest_network
from ._session_disk import SessionDisk

STOP_TIMEOUT = 30
_GUEST_CA_FILE = "/.msb/tls/ca.pem"
_LIVE = {
    SandboxStatus.RUNNING,
    SandboxStatus.STARTING,
    SandboxStatus.PAUSED,
    SandboxStatus.DRAINING,
}


async def _find(name: str, sandbox_id: str | None) -> SandboxHandle | None:
    try:
        handle = await Sandbox.get(name)
    except SandboxNotFoundError:
        return None
    if sandbox_id is not None and handle.id != sandbox_id:
        raise RuntimeError("The named sandbox was replaced outside xi.")
    return handle


async def _resume(handle: SandboxHandle) -> Sandbox:
    # A running guest can contain commands left by a previous worker.
    if handle.status in _LIVE:
        return await handle.restart(timeout=STOP_TIMEOUT, detached=True)
    return await handle.connect_or_start(detached=True)


class SessionSandbox:
    def __init__(self, root: Path, session_id: SessionId) -> None:
        self.directory = root / session_id.value
        self._original = f"xi-session-{session_id.value}"
        self._disk = SessionDisk(self.directory)

    @property
    def bridge_socket(self) -> Path:
        # A private, stable short path also fits Darwin's sockaddr_un.
        parent = Path(gettempdir()) / f"xi-vsock-{os.getuid()}"
        if len(os.fsencode(parent)) + 39 >= 104:
            parent = Path("/tmp") / f"xi-vsock-{os.getuid()}"
        parent.mkdir(mode=0o700, exist_ok=True)
        info = parent.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise RuntimeError("Insecure xi vsock directory.")
        name = hashlib.sha256(os.fsencode(self.directory.resolve())).hexdigest()[:32]
        return parent / (name + ".sock")

    async def start(
        self,
        session: Session,
        https_environment: Callable[[str], dict[str, str]] | None,
    ) -> Sandbox:
        self.directory.mkdir(parents=True, exist_ok=True)
        record = BootRecord.load(
            self.directory, self._original, session.environment.https_hosts
        )
        handle = await _find(record.name, record.sandbox_id)
        hosts = session.https_hosts
        if handle is not None and self._can_resume(record, hosts):
            sandbox = await _resume(handle)
        else:
            await self._preserve_work(handle, record)
            name = (
                f"{self._original}-{uuid4().hex}"
                if self._disk.exists
                else self._original
            )
            record = BootRecord(name, None, hosts, str(self.bridge_socket))
            record.save(self.directory)
            sandbox = await Sandbox.connect_or_create(
                name,
                image=self._disk.image()
                if self._disk.exists
                else session.environment.image,
                memory=1024,
                cpus=2,
                detached=True,
                network=guest_network(hosts),
                vsock={str(self.bridge_socket): 5000},
                env=https_environment(_GUEST_CA_FILE)
                if hosts and https_environment
                else None,
            )

        try:
            if record.sandbox_id is None:
                handle = await Sandbox.get(record.name)
                record._replace(sandbox_id=handle.id).save(self.directory)
            await self._retire_original()
        except BaseException:
            await sandbox.stop(timeout=STOP_TIMEOUT)
            raise
        return sandbox

    def _can_resume(self, record: BootRecord, hosts: tuple[str, ...]) -> bool:
        # If capture completed before a crash, the session-owned copy is authoritative.
        if record.name == self._original and self._disk.exists:
            return False
        return set(hosts) == set(record.https_hosts) and record.bridge_socket == str(
            self.bridge_socket
        )

    async def _preserve_work(
        self, handle: SandboxHandle | None, record: BootRecord
    ) -> None:
        if handle is None:
            if record.sandbox_id is not None and not self._disk.exists:
                raise RuntimeError("The session sandbox is missing.")
            return
        if handle.status in _LIVE:
            await handle.stop(timeout=STOP_TIMEOUT)
        if not self._disk.exists:
            await self._disk.capture(handle.name, handle.id)
        if handle.name != self._original:
            # A replacement uses the session-owned disk and can be removed before boot.
            await handle.destroy(force=True, timeout=STOP_TIMEOUT)

    async def _retire_original(self) -> None:
        source_id = self._disk.original_id
        if source_id is None:
            return
        source = await _find(self._original, source_id)
        if source is not None:
            await source.destroy(force=True, timeout=STOP_TIMEOUT)
        self._disk.forget_original()

    async def delete(self) -> None:
        if not self.directory.exists():
            return
        record = BootRecord.load(self.directory, self._original, ())
        handle = await _find(record.name, record.sandbox_id)
        if handle is not None:
            await handle.destroy(force=True, timeout=STOP_TIMEOUT)
        await self._retire_original()
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self.directory)
