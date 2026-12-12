from dataclasses import dataclass
from typing import TypeAlias

from ..run import RunId


@dataclass(frozen=True, slots=True)
class RunExecution:
    run_id: RunId


@dataclass(frozen=True, slots=True)
class SessionSummarization:
    through_run_id: RunId
    requires_queued_run: bool = False


JobOperation: TypeAlias = RunExecution | SessionSummarization
