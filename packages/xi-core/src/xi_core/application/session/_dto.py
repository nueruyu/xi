from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ..run import RunDTO


class InstructionTextRequest(BaseModel):
    ids: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(
        min_length=1, max_length=256
    )
    characters_only: bool = False
    bucketed: bool = False


class CreateSessionRequest(BaseModel):
    environment_id: str
    title: str = Field(default="New session", max_length=200)


class RenameSessionRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SessionDTO(BaseModel):
    id: str
    environment_id: str
    environment_name: str
    repositories: list[str]
    title: str
    created_at: str
    deleting: bool


class CreateSessionResponse(BaseModel):
    session: SessionDTO


class SessionListItemDTO(SessionDTO):
    work_state: Literal["approval", "running", "stopping", "queued"] | None
    queued_runs: int
    last_event_id: int = 0


class ListSessionsResponse(BaseModel):
    sessions: list[SessionListItemDTO]


class ListSessionRunsResponse(BaseModel):
    runs: list[RunDTO]
    partial: bool = Field(default=False, exclude_if=lambda value: not value)


class SessionTimelineEntryDTO(BaseModel):
    id: int
    run_id: str
    kind: str
    text: str
    detail: str | None
    repository: str | None
    tool_call_id: str | None = None
    observed_at: str | None = None
    diff_lines: int | None = Field(default=None, exclude_if=lambda value: value is None)
    text_deferred: bool = Field(default=False, exclude_if=lambda value: not value)
    detail_deferred: bool = Field(default=False, exclude_if=lambda value: not value)


class GetSessionResponse(BaseModel):
    history_through: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    session: SessionDTO
    runs: list[RunDTO]
    events: list[SessionTimelineEntryDTO]


class ListSessionEventsResponse(BaseModel):
    events: list[SessionTimelineEntryDTO]


class SaveSessionPolicyRequest(BaseModel):
    session: str


class SessionPolicyDTO(SaveSessionPolicyRequest):
    environment: str
