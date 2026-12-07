from dataclasses import dataclass
from typing import Literal

ToolExecutionOutcome = Literal["completed", "failed", "cancelled"]
ToolExecutionState = Literal["queued", "running"] | ToolExecutionOutcome


@dataclass(frozen=True, slots=True)
class ToolExecution:
    id: str
    call_id: str
    name: str
    arguments: object
    control: bool = False
    state: ToolExecutionState = "queued"
    progress: dict[str, object] | None = None

    @property
    def pending(self) -> bool:
        return self.state in {"queued", "running"}

    def receipt(self) -> dict[str, object]:
        value: dict[str, object] = {
            "execution_id": self.id,
            "tool": self.name,
            "status": self.state,
        }
        if self.progress is not None:
            value["progress"] = self.progress
        return value
