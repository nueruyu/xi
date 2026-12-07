import asyncio
import logging
import shutil
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import monotonic
from uuid import uuid4

from microsandbox import Sandbox, SandboxHandle, SandboxNotFoundError, SandboxStatus

from ._boot_record import BootRecord
from ._bridge_endpoint import bridge_socket
from ._defaults import BRIDGE_VSOCK_PORT
from ._diagnostics import error_trace
from ._environment import Environment
from ._network import guest_network
from ._persistent_disk import PersistentDisk
from ._sandbox_config import SandboxConfig

_logger = logging.getLogger(__name__)

_STOP_TIMEOUT_SECONDS = 30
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
        return await handle.restart(timeout=_STOP_TIMEOUT_SECONDS, detached=True)
    return await handle.connect_or_start(detached=True)


class PersistentSandbox:
    def __init__(self, directory: Path, name: str) -> None:
        self.directory = directory
        self._original = name
        self._disk = PersistentDisk(self.directory)

    @property
    def bridge_socket(self) -> Path:
        return bridge_socket(self.directory)

    @asynccontextmanager
    async def open(
        self,
        *,
        image: str,
        initial_https_hosts: tuple[str, ...],
        https_hosts: tuple[str, ...],
        https_environment: Callable[[str], dict[str, str]] | None = None,
    ) -> AsyncGenerator[Environment]:
        started = monotonic()
        _logger.info("sandbox.starting sandbox=%s", self._original)
        boot = asyncio.create_task(
            self._start(image, initial_https_hosts, https_hosts, https_environment)
        )
        try:
            sandbox = await asyncio.shield(boot)
        except asyncio.CancelledError:
            # Native boot may still return an owned VM after cancellation.
            sandbox = await boot
            await self._stop(sandbox)
            raise
        except Exception as exc:
            _logger.error(
                "sandbox.start.failed sandbox=%s elapsed=%.3fs error=%s",
                self._original,
                monotonic() - started,
                error_trace(exc),
            )
            raise
        _logger.info(
            "sandbox.started sandbox=%s elapsed=%.3fs",
            self._original,
            monotonic() - started,
        )
        try:
            yield Environment(sandbox, self.bridge_socket, sandbox_name=self._original)
        finally:
            await self._stop(sandbox)

    async def _stop(self, sandbox: Sandbox) -> None:
        started = monotonic()
        _logger.info("sandbox.stopping sandbox=%s", self._original)
        try:
            # The native SDK may return a Future. Keep shutdown alive on cancellation.
            shutdown = asyncio.ensure_future(
                sandbox.stop(timeout=_STOP_TIMEOUT_SECONDS)
            )
            try:
                await asyncio.shield(shutdown)
            except asyncio.CancelledError:
                await shutdown
                raise
        except asyncio.CancelledError:
            _logger.debug("sandbox.stop.cancelled sandbox=%s", self._original)
            raise
        except Exception as exc:
            _logger.error(
                "sandbox.stop.failed sandbox=%s elapsed=%.3fs error=%s",
                self._original,
                monotonic() - started,
                error_trace(exc),
            )
            raise
        else:
            _logger.info(
                "sandbox.stopped sandbox=%s elapsed=%.3fs",
                self._original,
                monotonic() - started,
            )

    async def _start(
        self,
        image: str,
        initial_https_hosts: tuple[str, ...],
        hosts: tuple[str, ...],
        https_environment: Callable[[str], dict[str, str]] | None,
    ) -> Sandbox:
        self.directory.mkdir(parents=True, exist_ok=True)
        record = BootRecord.load(self.directory, self._original, initial_https_hosts)
        handle = await _find(record.name, record.sandbox_id)
        if handle is not None and self._can_resume(record, hosts):
            _logger.debug("sandbox.resuming sandbox=%s id=%s", record.name, handle.id)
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
            config = SandboxConfig(image)
            _logger.info(
                "sandbox.creating sandbox=%s cpus=%d memory_mib=%d",
                name,
                config.cpus,
                config.memory_mib,
            )
            sandbox = await Sandbox.connect_or_create(
                name,
                image=self._disk.image() if self._disk.exists else config.image,
                memory=config.memory_mib,
                cpus=config.cpus,
                detached=True,
                network=guest_network(hosts),
                vsock={str(self.bridge_socket): BRIDGE_VSOCK_PORT},
                env=https_environment(_GUEST_CA_FILE)
                if hosts and https_environment
                else None,
            )

        try:
            if record.sandbox_id is None:
                handle = await Sandbox.get(record.name)
                record = record._replace(sandbox_id=handle.id)
                record.save(self.directory)
            _logger.debug(
                "sandbox.ready sandbox=%s physical_name=%s id=%s",
                self._original,
                record.name,
                record.sandbox_id,
            )
            await self._retire_original()
        except BaseException:
            await sandbox.stop(timeout=_STOP_TIMEOUT_SECONDS)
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
            await handle.stop(timeout=_STOP_TIMEOUT_SECONDS)
        if not self._disk.exists:
            await self._disk.capture(handle.name, handle.id)
        if handle.name != self._original:
            # A replacement uses the session-owned disk and can be removed before boot.
            await handle.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)

    async def _retire_original(self) -> None:
        source_id = self._disk.original_id
        if source_id is None:
            return
        source = await _find(self._original, source_id)
        if source is not None:
            await source.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)
        self._disk.forget_original()

    async def delete(self) -> None:
        if not self.directory.exists():
            return
        record = BootRecord.load(self.directory, self._original, ())
        handle = await _find(record.name, record.sandbox_id)
        if handle is not None:
            await handle.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)
        await self._retire_original()
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self.directory)
