import logging
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from typing import Literal
from uuid import uuid4

_logger = logging.getLogger(__name__)
_correlation: ContextVar[str | None] = ContextVar("sandbox_correlation", default=None)

ProcessKind = Literal["command", "managed"]
ActiveProcesses = Callable[[], tuple[tuple[str, ...], tuple[str, ...]]]


@contextmanager
def execution_context(correlation_id: str) -> Generator[None]:
    """Correlate guest operations with an opaque caller-owned identifier."""
    token = _correlation.set(correlation_id)
    try:
        yield
    finally:
        _correlation.reset(token)


class ProcessTrace:
    """Diagnostic metadata of one process, without retaining guest output."""

    def __init__(
        self, sandbox: str, kind: ProcessKind, active: ActiveProcesses
    ) -> None:
        self.sandbox = sandbox
        self.kind = kind
        self.operation = uuid4().hex
        self.correlation = _correlation.get()
        self.started = monotonic()
        self.active = active
        self.handle: str | None = None
        self.pid: int | None = None
        self.phase = "admission"
        self.last_event: str | None = None
        self.last_event_at: float | None = None
        self.stdout_bytes = 0
        self.stderr_bytes = 0

    @property
    def identity(self) -> str:
        return f"{self.operation}:{self.handle}:{self.pid}:{self.correlation}"

    def log(
        self,
        event: str,
        level: int = logging.DEBUG,
        *,
        error: BaseException | None = None,
        **details: object,
    ) -> None:
        if not _logger.isEnabledFor(level):
            return
        now = monotonic()
        idle = (
            None if self.last_event_at is None else round(now - self.last_event_at, 3)
        )
        commands, managed = self.active()
        _logger.log(
            level,
            "%s sandbox=%s operation=%s correlation=%s handle=%s pid=%s "
            "kind=%s phase=%s elapsed=%.3fs active_commands=%d "
            "active_managed=%d last_event=%s last_event_age=%s "
            "stdout_bytes=%d stderr_bytes=%d %s",
            event,
            self.sandbox,
            self.operation,
            self.correlation,
            self.handle,
            self.pid,
            self.kind,
            self.phase,
            now - self.started,
            len(commands),
            len(managed),
            self.last_event,
            idle,
            self.stdout_bytes,
            self.stderr_bytes,
            " ".join(f"{key}={value}" for key, value in details.items()),
            exc_info=error,
        )
        if level >= logging.WARNING:
            _logger.log(
                level,
                "process.active sandbox=%s operation=%s commands=%s managed=%s",
                self.sandbox,
                self.operation,
                commands,
                managed,
            )
