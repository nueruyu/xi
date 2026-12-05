from dataclasses import dataclass
from typing import TypeAlias

from ..run import RunId


@dataclass(frozen=True, slots=True)
class RunExecution:
    run_id: RunId


JobOperation: TypeAlias = RunExecution
