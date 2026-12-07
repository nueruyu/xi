import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Literal

from microsandbox import ExecEventType, ExecTimeoutError, MicrosandboxError, Stdin

from ._defaults import DEFAULT_COMMAND_TIMEOUT_SECONDS
from ._diagnostics import ProcessTrace, error_trace
from ._environment_state import EnvironmentState
from ._process_stream import Process
from .exceptions import (
    CommandOutputLimitExceeded,
    CommandTimeoutError,
    EnvironmentOperationError,
)

OutputChunk = Callable[[Literal["stdout", "stderr"], bytes], None]
AsyncOutputChunk = Callable[[Literal["stdout", "stderr"], bytes], Awaitable[None]]

DEFAULT_OUTPUT_BYTES = 1024 * 1024
_MAX_OUTPUT_MIB = 5
_MAX_COMMAND_TIMEOUT_SECONDS = 600
_TIMEOUT_DIAGNOSTIC_BYTES = 2048


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True, slots=True)
class GuestProcess:
    stdout: AsyncIterator[bytes]
    write: Callable[[bytes], Awaitable[None]]


class ProcessExecutor:
    """Execute and collect guest commands within a running environment."""

    def __init__(self, state: EnvironmentState) -> None:
        self._state = state

    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        max_output_bytes: int = DEFAULT_OUTPUT_BYTES,
        on_output: OutputChunk | None = None,
    ) -> CommandResult:
        if not 0 < max_output_bytes <= _MAX_OUTPUT_MIB * 1024 * 1024:
            raise ValueError(
                f"output limit must be between 1 byte and {_MAX_OUTPUT_MIB} MiB"
            )
        stdout, stderr = bytearray(), bytearray()

        async def collect(name: Literal["stdout", "stderr"], data: bytes) -> None:
            if len(stdout) + len(stderr) + len(data) > max_output_bytes:
                raise CommandOutputLimitExceeded(
                    f"command output exceeds {max_output_bytes} byte limit"
                )
            target = stdout if name == "stdout" else stderr
            target.extend(data)
            if on_output is not None and data:
                on_output(name, data)

        code = await self.execute_stream(
            argv, cwd=cwd, timeout=timeout, on_output=collect
        )
        return CommandResult(code, bytes(stdout), bytes(stderr))

    async def execute_stream(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_COMMAND_TIMEOUT_SECONDS,
        on_output: AsyncOutputChunk,
    ) -> int:
        """Consume both streams without accumulating the command's full output."""
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        if not 0 < timeout <= _MAX_COMMAND_TIMEOUT_SECONDS:
            raise ValueError(
                f"timeout must be between 0 and {_MAX_COMMAND_TIMEOUT_SECONDS} seconds"
            )

        trace = self._state.begin()
        trace.log("process.requested", timeout=timeout, kind="command")
        stream: Process | None = None
        stdout, stderr = bytearray(), bytearray()
        try:
            # One deadline covers admission and output, not just the stream.
            async with asyncio.timeout(timeout) as deadline:
                stream = Process(
                    await self._state.sandbox.exec_stream(
                        argv[0], list(argv[1:]), cwd=cwd, timeout=timeout
                    ),
                    trace,
                )
                if deadline.expired():
                    raise TimeoutError("admission returned after its deadline")
                async for event in stream.events():
                    if deadline.expired():
                        raise TimeoutError("stream returned after its deadline")
                    if event.event_type in {ExecEventType.STDOUT, ExecEventType.STDERR}:
                        data = event.data or b""
                        name: Literal["stdout", "stderr"] = (
                            "stdout"
                            if event.event_type == ExecEventType.STDOUT
                            else "stderr"
                        )
                        target = stdout if name == "stdout" else stderr
                        target.extend(data[-_TIMEOUT_DIAGNOSTIC_BYTES:])
                        del target[:-_TIMEOUT_DIAGNOSTIC_BYTES]
                        if data:
                            trace.phase = "output"
                            await on_output(name, data)
                    elif (
                        event.event_type == ExecEventType.EXITED
                        and event.code is not None
                    ):
                        return event.code
                    elif event.event_type == ExecEventType.FAILED:
                        raise EnvironmentOperationError("guest command failed to start")
                raise EnvironmentOperationError(
                    "command stream ended without an exit status"
                )
        except (TimeoutError, ExecTimeoutError) as exc:
            trace.log(
                "process.deadline", logging.WARNING, error=error_trace(exc)
            )
            if stream is None:
                raise CommandTimeoutError(
                    "command admission timed out; guest execution state unknown; "
                    "exit the environment context"
                ) from exc
            message = f"guest command exceeded {timeout} seconds"
            for label, output in (("stdout", stdout), ("stderr", stderr)):
                if output:
                    message += f"\n{label}: {output[-_TIMEOUT_DIAGNOSTIC_BYTES:].decode(errors='replace').rstrip()}"
            raise CommandTimeoutError(message) from exc
        except asyncio.CancelledError:
            trace.log("process.cancelled", logging.DEBUG)
            raise
        except Exception as exc:
            trace.log(
                "process.failed", logging.WARNING, error=error_trace(exc)
            )
            raise
        finally:
            try:
                if stream is None:
                    # Admission may have started a command without returning a handle.
                    self._state.invalidate("admission_unconfirmed", trace)
                else:
                    await self._close_stream(stream, trace)
            finally:
                self._state.finish(trace)

    @asynccontextmanager
    async def open_process(self, argv: Sequence[str]) -> AsyncGenerator[GuestProcess]:
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        trace = self._state.begin()
        trace.log("process.requested", kind="managed")
        try:
            handle = await self._state.sandbox.exec_stream(
                argv[0], list(argv[1:]), stdin=Stdin.pipe()
            )
        except BaseException as exc:
            trace.log(
                "process.admission.failed", logging.WARNING, error=error_trace(exc)
            )
            self._state.invalidate("admission_unconfirmed", trace)
            self._state.finish(trace)
            raise
        stream = Process(handle, trace)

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
                trace.phase = "stdin_close"
                trace.log("process.stdin.close.started")
                with suppress(MicrosandboxError):
                    await sink.close()
                trace.log("process.stdin.close.finished")
        except asyncio.CancelledError:
            trace.log("process.cancelled", logging.DEBUG)
            raise
        except Exception as exc:
            trace.log(
                "process.failed", logging.WARNING, error=error_trace(exc)
            )
            raise
        finally:
            try:
                await chunks.aclose()
                await self._close_stream(stream, trace)
            finally:
                self._state.finish(trace)

    async def _close_stream(self, stream: Process, trace: ProcessTrace) -> None:
        try:
            await stream.stop()
        except BaseException:
            self._state.invalidate("termination_unconfirmed", trace)
            raise
