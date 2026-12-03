from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import uuid4

from microsandbox import (
    ExecEvent,
    ExecEventType,
    ExecHandle,
    ExecTimeoutError,
    MicrosandboxError,
    Network,
    Sandbox,
    Stdin,
)

OutputChunk = Callable[[Literal["stdout", "stderr"], bytes], None]

_MAX_OUTPUT_BYTES = 1024 * 1024


class EnvironmentOperationError(RuntimeError):
    """A guest operation exceeded limits or could not complete reliably."""


class CommandOutputLimitExceeded(EnvironmentOperationError):
    """The combined stdout and stderr exceeded the requested capture budget."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True, slots=True)
class GuestProcess:
    stdout: AsyncIterator[bytes]
    write: Callable[[bytes], Awaitable[None]]


class Environment:
    """Concrete microVM operations for trusted application code, not model tools."""

    def __init__(self, sandbox: Sandbox, bridge_socket: Path | None = None) -> None:
        self.bridge_socket = bridge_socket
        self._sandbox = sandbox
        self._usable = True

    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = 30.0,
        max_output_bytes: int = _MAX_OUTPUT_BYTES,
        on_output: OutputChunk | None = None,
    ) -> CommandResult:
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        if not 0 < timeout <= 600:
            raise ValueError("timeout must be between 0 and 600 seconds")

        if not 0 < max_output_bytes <= 5 * 1024 * 1024:
            raise ValueError("output limit must be between 1 byte and 5 MiB")

        self._require_usable()
        stream: _CommandStream | None = None
        stdout, stderr = bytearray(), bytearray()
        try:
            # One deadline covers admission and output, not just the stream.
            async with asyncio.timeout(timeout) as deadline:
                stream = _CommandStream(
                    await self._sandbox.exec_stream(
                        argv[0], list(argv[1:]), cwd=cwd, timeout=timeout
                    )
                )
                if deadline.expired():
                    raise TimeoutError("admission returned after its deadline")
                async for event in stream.events():
                    if deadline.expired():
                        raise TimeoutError("stream returned after its deadline")
                    if event.event_type in {ExecEventType.STDOUT, ExecEventType.STDERR}:
                        data = event.data or b""
                        if len(stdout) + len(stderr) + len(data) > max_output_bytes:
                            raise CommandOutputLimitExceeded(
                                f"command output exceeds {max_output_bytes} byte limit"
                            )
                        target = (
                            stdout
                            if event.event_type == ExecEventType.STDOUT
                            else stderr
                        )
                        target.extend(data)
                        if on_output is not None and data:
                            on_output("stdout" if target is stdout else "stderr", data)
                    elif (
                        event.event_type == ExecEventType.EXITED
                        and event.code is not None
                    ):
                        return CommandResult(
                            event.code,
                            bytes(stdout),
                            bytes(stderr),
                        )
                    elif event.event_type == ExecEventType.FAILED:
                        raise EnvironmentOperationError("guest command failed to start")
                raise EnvironmentOperationError(
                    "command stream ended without an exit status"
                )
        except TimeoutError as exc:
            if stream is None:
                raise ExecTimeoutError(
                    "command admission timed out; guest execution state unknown; "
                    "exit the environment context"
                ) from exc
            message = f"guest command exceeded {timeout} seconds"
            for label, output in (("stdout", stdout), ("stderr", stderr)):
                if output:
                    message += (
                        f"\n{label}: {output[-2048:].decode(errors='replace').rstrip()}"
                    )
            raise ExecTimeoutError(message) from exc
        finally:
            if stream is None:
                # Native admission may have started a command despite cancellation.
                self._usable = False
            else:
                await self._close_stream(stream)

    @asynccontextmanager
    async def open_process(self, argv: Sequence[str]) -> AsyncGenerator[GuestProcess]:
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        self._require_usable()
        try:
            handle = await self._sandbox.exec_stream(
                argv[0], list(argv[1:]), stdin=Stdin.pipe()
            )
        except BaseException:
            self._usable = False
            raise
        stream = _CommandStream(handle)

        async def stdout() -> AsyncGenerator[bytes]:
            async for event in stream.events():
                if event.event_type == ExecEventType.STDOUT and event.data:
                    yield event.data
                elif event.event_type == ExecEventType.FAILED:
                    raise EnvironmentOperationError("guest process failed to start")

        chunks = stdout()
        try:
            sink = handle.take_stdin()
            if sink is None:
                raise EnvironmentOperationError("The guest process has no input pipe.")
            try:
                yield GuestProcess(chunks, sink.write)
            finally:
                with suppress(MicrosandboxError):
                    await sink.close()
        finally:
            await chunks.aclose()
            await self._close_stream(stream)

    async def _close_stream(self, stream: _CommandStream) -> None:
        try:
            await stream.stop()
        except BaseException:
            self._usable = False
            raise

    def _require_usable(self) -> None:
        if not self._usable:
            raise EnvironmentOperationError(
                "guest execution state unknown; exit the environment context"
            )

    async def read(self, path: str, *, max_bytes: int = 1024 * 1024) -> bytes:
        self._require_usable()
        if not 0 < max_bytes <= 5 * 1024 * 1024:
            raise ValueError("read limit must be between 1 byte and 5 MiB")
        data = bytearray()
        async for chunk in await self._sandbox.fs.read_stream(path):
            if len(data) + len(chunk) > max_bytes:
                raise EnvironmentOperationError(
                    "guest file exceeds configured read limit"
                )
            data.extend(chunk)
        return bytes(data)

    async def write(self, path: str, data: bytes) -> None:
        self._require_usable()
        await self._sandbox.fs.write(path, data)

    async def mkdir(self, path: str) -> None:
        self._require_usable()
        await self._sandbox.fs.mkdir(path)

    async def copy_from_host(self, source: Path, destination: str) -> None:
        self._require_usable()
        await self._sandbox.fs.copy_from_host(str(source), destination)

    async def download(self, source: str, destination: Path, *, max_bytes: int) -> None:
        """Transfer one guest artifact with a bound, without mounting the host."""
        self._require_usable()
        size = 0
        with destination.open("xb") as output:
            async for chunk in await self._sandbox.fs.read_stream(source):
                size += len(chunk)
                if size > max_bytes:
                    raise EnvironmentOperationError(
                        "Guest artifact exceeds the transfer limit."
                    )
                output.write(chunk)


class _CommandStream:
    """Keep a single owner of the SDK's one-shot terminal event."""

    def __init__(self, handle: ExecHandle) -> None:
        self._handle = handle
        self._pending: asyncio.Future[ExecEvent | None] | None = None
        self._terminal = False

    def _observe(self, event: ExecEvent | None) -> None:
        self._terminal = event is not None and (
            event.event_type == ExecEventType.FAILED
            or (event.event_type == ExecEventType.EXITED and event.code is not None)
        )

    async def events(self) -> AsyncIterator[ExecEvent]:
        while not self._terminal:
            pending = asyncio.ensure_future(self._handle.recv())
            self._pending = pending
            try:
                # Cancelling a Python wait can discard a status already read by the SDK.
                event = await asyncio.shield(pending)
            except asyncio.CancelledError:
                raise
            except BaseException:
                self._pending = None
                raise
            self._pending = None
            if event is None:
                return
            self._observe(event)
            yield event

    async def stop(self) -> None:
        if self._terminal:
            return
        pending, self._pending = self._pending, None
        try:
            async with asyncio.timeout(5):
                # A command may have exited before the kill reached it.
                with suppress(MicrosandboxError):
                    await self._handle.kill()
                if pending is not None:
                    self._observe(await pending)
                if not self._terminal:
                    # SDK wait discards output and raises its timeout only after exit.
                    with suppress(ExecTimeoutError):
                        await self._handle.wait()
        except Exception as exc:
            raise EnvironmentOperationError(
                "could not confirm guest command termination"
            ) from exc
        finally:
            if pending is not None and not pending.cancel() and not pending.cancelled():
                pending.exception()


@asynccontextmanager
async def open_environment(
    *,
    image: str,
    cpus: int = 2,
    memory: int = 1024,
    network: Network | None = None,
    bridge_socket: Path | None = None,
) -> AsyncGenerator[Environment]:
    """Own one temporary VM for a task; do not pass host mounts or credentials."""
    async with await Sandbox.create(
        f"xi-{uuid4().hex}",
        image=image,
        cpus=cpus,
        memory=memory,
        network=Network.none() if network is None else network,
        vsock={str(bridge_socket): 5000} if bridge_socket else None,
    ) as sandbox:
        yield Environment(sandbox, bridge_socket)
