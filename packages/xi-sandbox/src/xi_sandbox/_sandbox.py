import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from uuid import uuid4

from microsandbox import Network, Sandbox

from ._defaults import BRIDGE_VSOCK_PORT, DEFAULT_VM_CPUS, DEFAULT_VM_MEMORY_MIB
from ._diagnostics import error_trace
from ._environment import Environment
from ._sandbox_config import SandboxConfig

_logger = logging.getLogger(__name__)


@asynccontextmanager
async def open_environment(
    *,
    image: str,
    cpus: int = DEFAULT_VM_CPUS,
    memory: int = DEFAULT_VM_MEMORY_MIB,
    network: Network | None = None,
    bridge_socket: Path | None = None,
) -> AsyncGenerator[Environment]:
    """Own one temporary VM for a task; do not pass host mounts or credentials."""
    config = SandboxConfig(image, cpus, memory)
    name = f"xi-{uuid4().hex}"
    started = monotonic()
    _logger.info(
        "sandbox.starting sandbox=%s cpus=%d memory_mib=%d",
        name,
        config.cpus,
        config.memory_mib,
    )
    try:
        async with await Sandbox.create(
            name,
            image=config.image,
            cpus=config.cpus,
            memory=config.memory_mib,
            network=Network.none() if network is None else network,
            vsock={str(bridge_socket): BRIDGE_VSOCK_PORT} if bridge_socket else None,
        ) as sandbox:
            _logger.info(
                "sandbox.started sandbox=%s elapsed=%.3fs", name, monotonic() - started
            )
            try:
                yield Environment(sandbox, bridge_socket, sandbox_name=name)
            finally:
                _logger.info("sandbox.closing sandbox=%s", name)
    except BaseException as exc:
        _logger.debug(
            "sandbox.context.failed sandbox=%s error=%s", name, error_trace(exc)
        )
        raise
    finally:
        _logger.debug("sandbox.context.finished sandbox=%s", name)
