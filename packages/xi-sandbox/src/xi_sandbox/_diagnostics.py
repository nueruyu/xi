import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from traceback import extract_tb
from uuid import uuid4

_logger = logging.getLogger(__name__)
_correlation: ContextVar[str | None] = ContextVar("sandbox_correlation", default=None)


@contextmanager
def execution_context(correlation_id: str) -> Iterator[None]:
    """Correlate guest operations with an opaque caller-owned identifier."""
    token = _correlation.set(correlation_id)
    try:
        yield
    finally:
        _correlation.reset(token)


def error_trace(error: BaseException) -> str:
    """Record exception classes and stack locations, never arguments or values."""
    causes: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        frames = extract_tb(current.__traceback__) if current.__traceback__ else []
        locations = " > ".join(
            f"{frame.filename}:{frame.lineno}:{frame.name}" for frame in frames
        )
        causes.append(f"{type(current).__name__} [{locations}]")
        current = current.__cause__ or current.__context__
    return " <- ".join(causes)


class ProcessTrace:
    """Track the last observed state without retaining guest output."""

    def __init__(self, sandbox: str, active: int) -> None:
        self.sandbox = sandbox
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

    def log(
        self, event: str, level: int = logging.DEBUG, **details: object
    ) -> None:
        if not _logger.isEnabledFor(level):
            return
        now = monotonic()
        idle = (
            None
            if self.last_event_at is None
            else round(now - self.last_event_at, 3)
        )
        _logger.log(
            level,
            "%s sandbox=%s operation=%s correlation=%s handle=%s pid=%s "
            "phase=%s elapsed=%.3fs active_at_start=%d last_event=%s "
            "last_event_age=%s stdout_bytes=%d stderr_bytes=%d %s",
            event,
            self.sandbox,
            self.operation,
            self.correlation,
            self.handle,
            self.pid,
            self.phase,
            now - self.started,
            self.active,
            self.last_event,
            idle,
            self.stdout_bytes,
            self.stderr_bytes,
            " ".join(f"{key}={value}" for key, value in details.items()),
        )
