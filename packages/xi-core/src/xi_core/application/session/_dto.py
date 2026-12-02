from typing import Literal

from pydantic import BaseModel, Field

from ..history import SessionTimelineEntryDTO
from ..run import RunDTO, SessionUsage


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


class ConversationStartDTO(BaseModel):
    covered_run_ids: list[str]
    live_resume_cursor: int


class ConversationPageDTO(BaseModel):
    first_run_number: int
    total_runs: int
    active_run_id: str | None
    active_status: Literal["running", "stopping"] | None
    queued_runs: int


class GetSessionResponse(BaseModel):
    conversation_page: ConversationPageDTO | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    session_usage: SessionUsage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    history_through: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    conversation_start: ConversationStartDTO | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    session: SessionDTO
    runs: list[RunDTO]
    events: list[SessionTimelineEntryDTO]


class SaveSessionPolicyRequest(BaseModel):
    session: str


class SessionPolicyDTO(SaveSessionPolicyRequest):
    environment: str
    inherited_https_hosts: tuple[str, ...]
