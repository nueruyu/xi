from typing import Annotated

from pydantic import BaseModel, Field

from ...domain.tool_execution import ToolExecutionState


class InstructionTextRequest(BaseModel):
    ids: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(
        min_length=1, max_length=256
    )
    characters_only: bool = False
    bucketed: bool = False


class SessionTimelineEntryDTO(BaseModel):
    id: int
    run_id: str
    kind: str
    text: str
    detail: str | None
    repository: str | None
    tool_state: ToolExecutionState | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    tool_call_id: str | None = None
    observed_at: str | None = None
    diff_lines: int | None = Field(default=None, exclude_if=lambda value: value is None)
    text_deferred: bool = Field(default=False, exclude_if=lambda value: not value)
    detail_deferred: bool = Field(default=False, exclude_if=lambda value: not value)
    activity_id: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    output_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    tool_execution_id: str | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    model_request_id: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class ListSessionEventsResponse(BaseModel):
    events: list[SessionTimelineEntryDTO]
