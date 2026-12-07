import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

from microsandbox import ExecEventType, ExecTimeoutError, Stdin
from microsandbox import Sandbox as NativeSandbox

from ._defaults import DEFAULT_COMMAND_TIMEOUT_SECONDS
from ._diagnostics import ProcessKind, ProcessTrace
from ._process import Process
from ._sandbox_state import SandboxState
from .exceptions import (
    CommandOutputLimitExceeded,
    CommandTimeoutError,
    SandboxOperationError,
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


class ProcessExecutor:
    """Execute and collect guest commands within a running sandbox."""

    def __init__(
        self, sandbox: NativeSandbox, state: SandboxState, name: str | None
    ) -> None:
        self._sandbox = sandbox
        self._state = state
        self._name = name or uuid4().hex
        self._active: dict[str, ProcessTrace] = {}

    def _active_processes(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        commands: list[str] = []
        managed: list[str] = []
        for trace in self._active.values():
            target = commands if trace.kind == "command" else managed
            target.append(trace.identity)
        return tuple(commands), tuple(managed)

    def _begin(self, kind: ProcessKind) -> ProcessTrace:
        self._state.require_usable()
        trace = ProcessTrace(self._name, kind, self._active_processes)
        self._active[trace.operation] = trace
        return trace

    def _finish(self, trace: ProcessTrace) -> None:
        del self._active[trace.operation]
        trace.log("process.operation.finished")

    def _invalidate(self, reason: str, trace: ProcessTrace) -> None:
        self._state.invalidate()
        trace.log("sandbox.invalidated", logging.WARNING, reason=reason)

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

        trace = self._begin("command")
        trace.log("process.requested", timeout=timeout)
        stream: Process | None = None
        stdout, stderr = bytearray(), bytearray()
        try:
            # One deadline covers admission and output, not just the stream.
            async with asyncio.timeout(timeout) as deadline:
                stream = Process(
                    await self._sandbox.exec_stream(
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
                        raise SandboxOperationError("guest command failed to start")
                raise SandboxOperationError(
                    "command stream ended without an exit status"
                )
        except (TimeoutError, ExecTimeoutError) as exc:
            trace.log("process.deadline", logging.WARNING, error=exc)
            if stream is None:
                raise CommandTimeoutError(
                    "command admission timed out; guest execution state unknown; "
                    "exit the sandbox context"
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
            trace.log("process.failed", logging.WARNING, error=exc)
            raise
        finally:
            try:
                if stream is None:
                    # Admission may have started a command without returning a handle.
                    self._invalidate("admission_unconfirmed", trace)
                else:
                    await self._close_stream(stream, trace)
            finally:
                self._finish(trace)

    @asynccontextmanager
    async def open_process(self, argv: Sequence[str]) -> AsyncGenerator[Process]:
        if not argv or not argv[0]:
            raise ValueError("argv must contain an executable")
        trace = self._begin("managed")
        trace.log("process.requested")
        try:
            handle = await self._sandbox.exec_stream(
                argv[0], list(argv[1:]), stdin=Stdin.pipe()
            )
        except BaseException as exc:
            trace.log("process.admission.failed", logging.WARNING, error=exc)
            self._invalidate("admission_unconfirmed", trace)
            self._finish(trace)
            raise
        stream = Process(handle, trace)
        try:
            stream.open_stdin()
            yield stream
        except asyncio.CancelledError:
            trace.log("process.cancelled", logging.DEBUG)
            raise
        except Exception as exc:
            trace.log("process.failed", logging.WARNING, error=exc)
            raise
        finally:
            try:
                try:
                    await stream.close_io()
                except BaseException as exc:
                    trace.log("process.io.close.failed", logging.WARNING, error=exc)
                    raise
                finally:
                    await self._close_stream(stream, trace)
            finally:
                self._finish(trace)

    async def _close_stream(self, stream: Process, trace: ProcessTrace) -> None:
        try:
            await stream.stop()
        except BaseException:
            self._invalidate("termination_unconfirmed", trace)
            raise
