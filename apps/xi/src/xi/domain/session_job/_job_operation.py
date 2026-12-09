from dataclasses import dataclass
from typing import TypeAlias

from ..run import RunId


@dataclass(frozen=True, slots=True)
class RunExecution:
    run_id: RunId


@dataclass(frozen=True, slots=True)
class RunSummarization:
    run_id: RunId


@dataclass(frozen=True, slots=True)
class SessionSummarization:
    run_id: RunId


JobOperation: TypeAlias = RunExecution | RunSummarization | SessionSummarization
