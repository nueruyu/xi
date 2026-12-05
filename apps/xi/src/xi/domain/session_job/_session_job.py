from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from ..exceptions import ConflictError
from ..session import SessionId
from ._job_operation import JobOperation

JobOutcome = Literal["completed", "failed", "cancelled", "interrupted"]
JobStatus = Literal["queued", "running", "cancelling"] | JobOutcome


@dataclass(frozen=True, slots=True)
class SessionJobId:
    value: str


@dataclass(frozen=True, slots=True)
class SessionJob:
    id: SessionJobId
    session_id: SessionId
    operation: JobOperation
    status: JobStatus
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    queue_order: int = 0

    @property
    def terminal(self) -> bool:
        return self.status in {"completed", "failed", "cancelled", "interrupted"}

    @property
    def executing(self) -> bool:
        return self.status in {"running", "cancelling"}

    def start(self, now: datetime) -> "SessionJob":
        if self.status != "queued":
            raise ConflictError("Only a queued job can start.")
        return replace(self, status="running", started_at=now)

    def cancel(self, now: datetime) -> "SessionJob":
        if self.status == "queued":
            return replace(self, status="cancelled", finished_at=now)
        if self.status == "running":
            return replace(self, status="cancelling")
        return self

    def finish(
        self, outcome: JobOutcome, now: datetime, error: str | None = None
    ) -> "SessionJob":
        if not self.executing:
            raise ConflictError("Only an executing job can finish.")
        return replace(self, status=outcome, finished_at=now, error=error)
