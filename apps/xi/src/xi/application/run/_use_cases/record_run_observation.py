from ....domain.exceptions import ConflictError
from ....domain.tool_execution import (
    ToolExecution,
    ToolExecutionRepository,
)
from .._observations import (
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolExecutionSummarized,
    ToolFinished,
    ToolStarted,
)


class RecordRunObservation:
    """Update execution state and append its event in the caller's transaction."""

    def __init__(
        self, executions: ToolExecutionRepository, record: RecordObservation
    ) -> None:
        self._executions = executions
        self._record = record

    async def execute(self, observation: RunObservation) -> None:
        observed = observation.observed
        if isinstance(observed, ToolCall):
            await self._executions.add(
                ToolExecution(
                    observed.execution_id,
                    observation.run_id,
                    observed.call_id,
                    observed.name,
                    observed.arguments,
                )
            )
        elif isinstance(observed, (ToolStarted, ToolFinished, ToolExecutionSummarized)):
            execution = await self._executions.get(observation.run_id, observed.call_id)
            if execution is not None:
                if execution.name != observed.name or (
                    observed.execution_id is not None
                    and execution.id != observed.execution_id
                ):
                    raise ConflictError("Tool execution identity does not match.")
                match observed:
                    case ToolStarted():
                        execution = execution.start()
                    case ToolFinished():
                        execution = execution.finish(observed.outcome, observed.detail)
                    case ToolExecutionSummarized():
                        execution = execution.summarize(observed.summary)
                await self._executions.save(execution)
            elif observed.execution_id is not None:
                raise ConflictError("Tool execution not found.")
            # Historical untracked calls have events but no execution identity.
        await self._record(observation)
