from abc import ABC, abstractmethod

from ...domain.run import RunId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolCallReference,
    ToolExecution,
    ToolExecutionOutcome,
)


class ToolExecutionRecorder(ABC):
    @abstractmethod
    async def launch(
        self,
        run_id: RunId,
        call: ToolCallReference,
        arguments: str,
        execution: ToolExecution,
    ) -> None: ...

    @abstractmethod
    async def start(
        self, run_id: RunId, call: ToolCallReference, execution: ToolExecution
    ) -> None: ...

    @abstractmethod
    async def finish(
        self,
        run_id: RunId,
        call: ToolCallReference,
        outcome: ToolExecutionOutcome,
        detail: str,
    ) -> None: ...

    @abstractmethod
    async def progress(
        self, run_id: RunId, call: ToolCallReference, preview: ProcessOutput
    ) -> None: ...
