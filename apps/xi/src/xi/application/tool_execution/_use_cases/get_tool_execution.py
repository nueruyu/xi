from ....domain.session import SessionId
from ....domain.tool_execution import ToolExecutionId, ToolExecutionRepository
from ...exceptions import NotFoundError
from .._dto import ToolExecutionResponse, ToolExecutionSummaryDTO


class GetToolExecution:
    def __init__(self, executions: ToolExecutionRepository) -> None:
        self._executions = executions

    async def execute(
        self, session_id: str, execution_id: str
    ) -> ToolExecutionResponse:
        execution = await self._executions.get_in_session(
            SessionId(session_id), ToolExecutionId(execution_id)
        )
        if execution is None:
            raise NotFoundError("Tool execution not found.")
        summary = execution.summary
        return ToolExecutionResponse(
            id=execution.id.value,
            run_id=execution.run_id.value,
            call_id=execution.call_id,
            name=execution.name,
            arguments=execution.arguments,
            state=execution.state,
            result=execution.result,
            summary=ToolExecutionSummaryDTO(
                content=summary.content,
                original_bytes=summary.original_bytes,
                summary_bytes=summary.summary_bytes,
                metadata=summary.metadata,
            )
            if summary is not None
            else None,
        )
