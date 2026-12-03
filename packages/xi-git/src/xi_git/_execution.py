from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: bytes
    stderr: bytes


class GitExecution(ABC):
    """The command and transfer capabilities needed to operate on a worktree."""

    DEFAULT_TIMEOUT_SECONDS: ClassVar[int] = 30
    DEFAULT_OUTPUT_BYTES: ClassVar[int] = 1024 * 1024

    @abstractmethod
    async def execute(
        self,
        argv: Sequence[str],
        *,
        cwd: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_output_bytes: int = DEFAULT_OUTPUT_BYTES,
    ) -> CommandResult: ...

    @abstractmethod
    async def mkdir(self, path: str) -> None: ...

    @abstractmethod
    async def copy_from_host(self, source: Path, destination: str) -> None: ...
