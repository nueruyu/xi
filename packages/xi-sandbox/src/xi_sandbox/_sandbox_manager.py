import asyncio
import hashlib
import json
import logging
import re
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from time import monotonic
from uuid import uuid4

from microsandbox import Sandbox as NativeSandbox
from microsandbox import SandboxHandle, SandboxNotFoundError, SandboxStatus

from ._boot_record import BootRecord
from ._bridge_endpoint import bridge_socket
from ._defaults import BRIDGE_VSOCK_PORT
from ._sandbox import Sandbox
from ._sandbox_config import SandboxConfig
from ._sandbox_storage import SandboxStorage

_logger = logging.getLogger(__name__)
_STOP_TIMEOUT_SECONDS = 30
_GUEST_CA_FILE = "/.msb/tls/ca.pem"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_LIVE = {
    SandboxStatus.RUNNING,
    SandboxStatus.STARTING,
    SandboxStatus.PAUSED,
    SandboxStatus.DRAINING,
}


def _vsock(config: SandboxConfig) -> dict[str, int] | None:
    if config.bridge_socket is None:
        return None
    return {str(config.bridge_socket): BRIDGE_VSOCK_PORT}


def _environment_digest(environment: Mapping[str, str] | None) -> str:
    return hashlib.sha256(
        json.dumps(dict(environment or {}), sort_keys=True).encode()
    ).hexdigest()


async def _find(name: str, sandbox_id: str | None) -> SandboxHandle | None:
    try:
        handle = await NativeSandbox.get(name)
    except SandboxNotFoundError:
        return None
    if sandbox_id is not None and handle.id != sandbox_id:
        raise RuntimeError("The named sandbox was replaced outside its manager.")
    return handle


async def _resume(handle: SandboxHandle) -> NativeSandbox:
    # A running guest can contain commands left by a previous worker.
    if handle.status in _LIVE:
        return await handle.restart(timeout=_STOP_TIMEOUT_SECONDS, detached=True)
    return await handle.connect_or_start(detached=True)


async def _stop(sandbox: NativeSandbox, name: str) -> None:
    started = monotonic()
    _logger.info("sandbox.stopping sandbox=%s", name)
    try:
        # The native SDK may return a Future rather than a coroutine.
        shutdown = asyncio.ensure_future(sandbox.stop(timeout=_STOP_TIMEOUT_SECONDS))
        try:
            await asyncio.shield(shutdown)
        except asyncio.CancelledError:
            await shutdown
            _logger.info(
                "sandbox.stopped sandbox=%s elapsed=%.3fs",
                name,
                monotonic() - started,
            )
            raise
    except asyncio.CancelledError:
        raise
    except Exception:
        _logger.exception(
            "sandbox.stop.failed sandbox=%s elapsed=%.3fs",
            name,
            monotonic() - started,
        )
        raise
    else:
        _logger.info(
            "sandbox.stopped sandbox=%s elapsed=%.3fs", name, monotonic() - started
        )


class SandboxManager:
    """Own named persistent and disposable sandbox lifecycles."""

    def __init__(
        self,
        root: Path,
        *,
        name_prefix: str = "xi-",
        https_environment: Callable[[str], dict[str, str]] | None = None,
    ) -> None:
        self._root = root
        self._name_prefix = name_prefix
        self._https_environment = https_environment
        self._opened: set[str] = set()

    def directory(self, name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise ValueError("Invalid sandbox name.")
        return self._root / name

    def _storage(self, name: str) -> SandboxStorage:
        return SandboxStorage(self.directory(name), self._name_prefix + name)

    @staticmethod
    @asynccontextmanager
    async def temporary(config: SandboxConfig) -> AsyncGenerator[Sandbox]:
        name = f"xi-{uuid4().hex}"
        started = monotonic()
        _logger.info(
            "sandbox.starting sandbox=%s cpus=%d memory_mib=%d",
            name,
            config.cpus,
            config.memory_mib,
        )
        try:
            async with await NativeSandbox.create(
                name,
                image=config.image,
                cpus=config.cpus,
                memory=config.memory_mib,
                network=config.guest_network(),
                vsock=_vsock(config),
                env=config.environment,
            ) as native:
                _logger.info(
                    "sandbox.started sandbox=%s elapsed=%.3fs",
                    name,
                    monotonic() - started,
                )
                sandbox = Sandbox(native, config.bridge_socket, sandbox_name=name)
                try:
                    yield sandbox
                finally:
                    sandbox.invalidate()
                    _logger.info("sandbox.closing sandbox=%s", name)
        except asyncio.CancelledError:
            raise
        except Exception:
            _logger.exception("sandbox.context.failed sandbox=%s", name)
            raise
        finally:
            _logger.debug("sandbox.context.finished sandbox=%s", name)

    @asynccontextmanager
    async def open(
        self,
        name: str,
        config: SandboxConfig,
        *,
        initial_https_hosts: tuple[str, ...] = (),
    ) -> AsyncGenerator[Sandbox]:
        # Only the allowlist form has a persisted, comparable network policy.
        if config.network is not None:
            raise ValueError("Named sandboxes require an HTTPS allowlist.")
        storage = self._storage(name)
        if name in self._opened:
            raise RuntimeError("This sandbox is already open.")
        config = replace(
            config,
            bridge_socket=config.bridge_socket or bridge_socket(storage.directory),
        )
        environment = dict(config.environment or {})
        if config.https_hosts and self._https_environment is not None:
            environment.update(self._https_environment(_GUEST_CA_FILE))
        config = replace(config, environment=environment or None)
        self._opened.add(name)
        try:
            started = monotonic()
            _logger.info("sandbox.starting sandbox=%s", storage.original_name)
            boot = asyncio.create_task(
                self._start(storage, config, initial_https_hosts)
            )
            try:
                native, record = await asyncio.shield(boot)
            except asyncio.CancelledError:
                # Native boot can return an owned VM after cancellation.
                native, record = await boot
                await _stop(native, record.name)
                raise
            except Exception:
                _logger.exception(
                    "sandbox.start.failed sandbox=%s elapsed=%.3fs",
                    storage.original_name,
                    monotonic() - started,
                )
                raise
            _logger.info(
                "sandbox.started sandbox=%s id=%s elapsed=%.3fs",
                record.name,
                record.sandbox_id,
                monotonic() - started,
            )
            sandbox = Sandbox(native, config.bridge_socket, sandbox_name=record.name)
            try:
                yield sandbox
            finally:
                sandbox.invalidate()
                await _stop(native, record.name)
        finally:
            self._opened.remove(name)

    async def _start(
        self,
        storage: SandboxStorage,
        config: SandboxConfig,
        initial_https_hosts: tuple[str, ...],
    ) -> tuple[NativeSandbox, BootRecord]:
        storage.directory.mkdir(parents=True, exist_ok=True)
        record = storage.load(initial_https_hosts)
        if record.image is not None and record.image != config.image:
            raise ValueError("A persistent sandbox cannot change its base image.")
        desired = BootRecord.for_config(
            record.name, config, _environment_digest(config.environment)
        )
        handle = await _find(record.name, record.sandbox_id)
        disk = storage.disk
        if (
            handle is not None
            and record.matches(desired)
            and not (record.name == storage.original_name and disk.exists)
        ):
            _logger.debug("sandbox.resuming sandbox=%s id=%s", record.name, handle.id)
            native = await _resume(handle)
            record = desired._replace(sandbox_id=record.sandbox_id)
        else:
            await self._preserve_work(storage, handle, record)
            physical_name = (
                f"{storage.original_name}-{uuid4().hex}"
                if disk.exists
                else storage.original_name
            )
            record = desired._replace(name=physical_name)
            storage.save(record)
            _logger.info(
                "sandbox.creating sandbox=%s cpus=%d memory_mib=%d",
                record.name,
                config.cpus,
                config.memory_mib,
            )
            native = await NativeSandbox.connect_or_create(
                record.name,
                image=disk.image() if disk.exists else config.image,
                memory=config.memory_mib,
                cpus=config.cpus,
                detached=True,
                network=config.guest_network(),
                vsock=_vsock(config),
                env=dict(config.environment) if config.environment else None,
            )

        try:
            if record.sandbox_id is None:
                handle = await NativeSandbox.get(record.name)
                record = record._replace(sandbox_id=handle.id)
            storage.save(record)
            await self._retire_original(storage)
        except BaseException:
            await _stop(native, record.name)
            raise
        return native, record

    async def _preserve_work(
        self,
        storage: SandboxStorage,
        handle: SandboxHandle | None,
        record: BootRecord,
    ) -> None:
        disk = storage.disk
        if handle is None:
            if record.sandbox_id is not None and not disk.exists:
                raise RuntimeError("The named sandbox is missing.")
            return
        if handle.status in _LIVE:
            await handle.stop(timeout=_STOP_TIMEOUT_SECONDS)
        if not disk.exists:
            await disk.capture(handle.name, handle.id)
        if handle.name != storage.original_name:
            await handle.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)

    async def _retire_original(self, storage: SandboxStorage) -> None:
        disk = storage.disk
        source_id = disk.original_id
        if source_id is None:
            return
        source = await _find(storage.original_name, source_id)
        if source is not None:
            await source.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)
        disk.forget_original()

    async def delete(self, name: str) -> None:
        if name in self._opened:
            raise RuntimeError("Cannot delete an open sandbox.")
        storage = self._storage(name)
        if not storage.directory.exists():
            return
        record = storage.load()
        handle = await _find(record.name, record.sandbox_id)
        if handle is not None:
            await handle.destroy(force=True, timeout=_STOP_TIMEOUT_SECONDS)
        await self._retire_original(storage)
        await storage.delete()
