from ....domain.exceptions import ConflictError
from ....domain.tool_execution import (
    ToolExecution,
    ToolExecutionRepository,
    ToolExecutionSummary,
)
from .._observations import (
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolOutputSummary,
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
        elif isinstance(observed, (ToolStarted, ToolFinished, ToolOutputSummary)):
            execution = await self._executions.get(observation.run_id, observed.call_id)
            if execution is not None:
                if execution.name != observed.name:
                    raise ConflictError("Tool execution name does not match.")
                match observed:
                    case ToolStarted():
                        execution = execution.start()
                    case ToolFinished():
                        execution = execution.finish(observed.outcome, observed.detail)
                    case ToolOutputSummary():
                        if execution.id != observed.execution_id:
                            raise ConflictError("Tool execution ID does not match.")
                        execution = execution.summarize(
                            ToolExecutionSummary(
                                observed.content,
                                observed.original_bytes,
                                observed.summary_bytes,
                                observed.metadata,
                            )
                        )
                await self._executions.save(execution)
            elif isinstance(observed, ToolOutputSummary):
                raise ConflictError("Tool execution not found.")
            # Historical untracked calls have events but no execution identity.
        await self._record(observation)
