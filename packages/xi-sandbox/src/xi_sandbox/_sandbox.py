from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

from microsandbox import Sandbox as NativeSandbox

from ._defaults import DEFAULT_COMMAND_TIMEOUT_SECONDS
from ._filesystem import DEFAULT_FILE_READ_BYTES, FileSystem
from ._process import Process
from ._process_executor import (
    DEFAULT_OUTPUT_BYTES,
    AsyncOutputChunk,
    CommandResult,
    OutputChunk,
    ProcessExecutor,
)
from ._sandbox_state import SandboxState


class Sandbox:
    """Trusted operation facade for the lifetime of a running sandbox."""

    def __init__(
        self,
        sandbox: NativeSandbox,
        bridge_socket: Path | None = None,
        *,
        sandbox_name: str | None = None,
    ) -> None:
        self.bridge_socket = bridge_socket
        self._state = SandboxState()
        self._processes = ProcessExecutor(sandbox, self._state, sandbox_name)
        self._files = FileSystem(sandbox, self._state)

    def invalidate(self) -> None:
        self._state.invalidate()

    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        max_output_bytes: int = DEFAULT_OUTPUT_BYTES,
        on_output: OutputChunk | None = None,
    ) -> CommandResult:
        return await self._processes.execute(
            argv,
            cwd=cwd,
            timeout=timeout,
            max_output_bytes=max_output_bytes,
            on_output=on_output,
        )

    async def execute_stream(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        on_output: AsyncOutputChunk,
    ) -> int:
        return await self._processes.execute_stream(
            argv, cwd=cwd, timeout=timeout, on_output=on_output
        )

    @asynccontextmanager
    async def open_process(self, argv: Sequence[str]) -> AsyncGenerator[Process]:
        async with self._processes.open_process(argv) as process:
            yield process

    async def read(
        self, path: str, *, max_bytes: int = DEFAULT_FILE_READ_BYTES
    ) -> bytes:
        return await self._files.read(path, max_bytes=max_bytes)

    async def write(self, path: str, data: bytes) -> None:
        await self._files.write(path, data)

    async def mkdir(self, path: str) -> None:
        await self._files.mkdir(path)

    async def copy_from_host(self, source: Path, destination: str) -> None:
        await self._files.copy_from_host(source, destination)

    async def download(self, source: str, destination: Path, *, max_bytes: int) -> None:
        await self._files.download(source, destination, max_bytes=max_bytes)
