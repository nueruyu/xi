import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from time import monotonic

from microsandbox import (
    ExecEvent,
    ExecEventType,
    ExecHandle,
    ExecSink,
    ExecTimeoutError,
    MicrosandboxError,
)

from ._diagnostics import ProcessTrace
from .exceptions import CommandTerminationError, SandboxOperationError

_TERMINATION_TIMEOUT_SECONDS = 5


class Process:
    """One guest process and the sole owner of its SDK event stream."""

    def __init__(self, handle: ExecHandle, trace: ProcessTrace) -> None:
        self._handle = handle
        self._trace = trace
        trace.handle = handle.id
        trace.log("process.handle.acquired")
        self._pending: asyncio.Future[ExecEvent | None] | None = None
        self._terminal = False
        self._stdin: ExecSink | None = None
        self._stdout = self._read_stdout()

    def _observe(self, event: ExecEvent | None) -> None:
        trace = self._trace
        if event is None:
            trace.log("process.stream.closed")
            return
        trace.last_event = str(event.event_type.value)
        trace.last_event_at = monotonic()
        if event.event_type == ExecEventType.STARTED:
            trace.pid = event.pid
            trace.log("process.started")
        elif event.event_type == ExecEventType.STDOUT:
            trace.stdout_bytes += len(event.data or b"")
        elif event.event_type == ExecEventType.STDERR:
            trace.stderr_bytes += len(event.data or b"")
        elif event.event_type == ExecEventType.EXITED:
            trace.log("process.exited", exit_code=event.code)
        elif event.event_type == ExecEventType.FAILED:
            trace.log(
                "process.spawn.failed",
                logging.WARNING,
                reason=(event.data or b"").decode(errors="replace"),
            )
        self._terminal = event.event_type == ExecEventType.FAILED or (
            event.event_type == ExecEventType.EXITED and event.code is not None
        )

    async def events(self) -> AsyncIterator[ExecEvent]:
        while not self._terminal:
            self._trace.phase = "recv"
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
            self._observe(event)
            if event is None:
                return
            yield event

    @property
    def stdout(self) -> AsyncIterator[bytes]:
        return self._stdout

    def open_stdin(self) -> None:
        self._stdin = self._handle.take_stdin()
        if self._stdin is None:
            raise SandboxOperationError("The guest process has no input pipe.")

    async def write(self, data: bytes) -> None:
        if self._stdin is None:
            raise SandboxOperationError("The guest process has no open input pipe.")
        await self._stdin.write(data)

    async def _read_stdout(self) -> AsyncGenerator[bytes, None]:
        async for event in self.events():
            if event.event_type == ExecEventType.STDOUT and event.data:
                yield event.data
            elif event.event_type == ExecEventType.FAILED:
                raise SandboxOperationError("guest process failed to start")

    async def close_io(self) -> None:
        try:
            if self._stdin is not None:
                self._trace.phase = "stdin_close"
                self._trace.log("process.stdin.close.started")
                try:
                    await self._stdin.close()
                except MicrosandboxError as exc:
                    self._trace.log("process.stdin.close.failed", error=exc)
                else:
                    self._trace.log("process.stdin.close.finished")
                finally:
                    self._stdin = None
        finally:
            await self._stdout.aclose()

    async def stop(self) -> None:
        if self._terminal:
            return
        trace = self._trace
        pending, self._pending = self._pending, None
        started = monotonic()
        trace.phase = "kill"
        trace.log("process.termination.started", pending_recv=pending is not None)
        try:
            async with asyncio.timeout(_TERMINATION_TIMEOUT_SECONDS):
                trace.log("process.kill.started")
                try:
                    await self._handle.kill()
                except MicrosandboxError as exc:
                    # A command may already have exited. Confirm below.
                    trace.log("process.kill.failed", error=exc)
                else:
                    trace.log("process.kill.finished")
                if pending is not None:
                    trace.phase = "pending_recv"
                    trace.log("process.pending_recv.started")
                    self._observe(await pending)
                    trace.log("process.pending_recv.finished")
                if not self._terminal:
                    trace.phase = "wait"
                    trace.log("process.wait.started")
                    try:
                        await self._handle.wait()
                    except ExecTimeoutError:
                        # The SDK raises its execution timeout only after exit.
                        trace.log("process.wait.deadline_exit")
                    else:
                        trace.log("process.wait.finished")
                    self._terminal = True
            trace.log(
                "process.termination.confirmed",
                termination_elapsed=round(monotonic() - started, 3),
            )
        except BaseException as exc:
            trace.log(
                "process.termination.failed",
                logging.ERROR,
                termination_elapsed=round(monotonic() - started, 3),
                error=exc,
            )
            if not isinstance(exc, Exception):
                raise
            raise CommandTerminationError(
                "could not confirm guest command termination"
            ) from exc
        finally:
            if pending is not None and not pending.cancel() and not pending.cancelled():
                pending.exception()
