from pydantic import BaseModel

from ...domain.tool_execution import ToolExecutionState


class ToolExecutionSummaryDTO(BaseModel):
    content: str
    original_bytes: int
    summary_bytes: int
    metadata: dict[str, object]


class ToolExecutionResponse(BaseModel):
    id: str
    run_id: str
    call_id: str
    name: str
    arguments: str | None
    state: ToolExecutionState
    result: str | None
    summary: ToolExecutionSummaryDTO | None
