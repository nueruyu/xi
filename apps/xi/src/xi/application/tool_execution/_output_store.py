from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId

OutputStream = Literal["stdout", "stderr"]
OutputStatus = Literal["complete", "truncated", "failed"]

MAX_OUTPUT_READ_BYTES = 16 * 1024
MAX_OUTPUT_SEARCH_MATCHES = 20
MAX_OUTPUT_SEARCH_BYTES = 256


@dataclass(frozen=True, slots=True)
class OutputStorageResult:
    stdout_bytes: int
    stderr_bytes: int
    stdout_saved_bytes: int
    stderr_saved_bytes: int
    status: OutputStatus
    reason: str | None


@dataclass(frozen=True, slots=True)
class OutputPage:
    data: bytes
    offset: int
    total_bytes: int


class ToolOutputStore(ABC):
    @abstractmethod
    async def read(
        self,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        stream: OutputStream,
        offset: int,
        limit: int,
        *,
        tail: bool = False,
    ) -> OutputPage: ...

    @abstractmethod
    async def search(
        self,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        stream: OutputStream,
        query: bytes,
        offset: int,
    ) -> list[int]: ...

    @abstractmethod
    async def delete(self, session_id: SessionId) -> None: ...
