from dataclasses import dataclass
from typing import Literal

from ...domain.environment import EnvironmentSpec

Publication = Literal["none", "push", "pull_request"]
RunStatus = Literal[
    "queued", "running", "stopping", "stopped", "completed", "failed", "interrupted"
]


@dataclass(frozen=True, slots=True)
class Session:
    id: str
    environment_id: str
    environment: EnvironmentSpec
    title: str
    created_at: str
    deleting: bool = False

    @property
    def sandbox_name(self) -> str:
        return f"xi-session-{self.id}"


@dataclass(frozen=True, slots=True)
class Instruction:
    id: str
    session_id: str
    prompt: str
    publication: Publication
    created_at: str


@dataclass(frozen=True, slots=True)
class Run:
    id: str
    initial_instruction: Instruction
    status: RunStatus
    created_at: str

    @property
    def session_id(self) -> str:
        return self.initial_instruction.session_id


@dataclass(frozen=True, slots=True)
class RunEvent:
    run_id: str
    kind: str
    text: str = ""
    detail: str | None = None
    repository: str | None = None
    id: int = 0
