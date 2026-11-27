from pydantic import BaseModel, Field

from ..run import RunDTO


class CreateSessionRequest(BaseModel):
    environment_id: str
    title: str = Field(default="New session", max_length=200)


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


class ListSessionsResponse(BaseModel):
    sessions: list[SessionDTO]


class SessionTimelineEntryDTO(BaseModel):
    id: int
    run_id: str
    kind: str
    text: str
    detail: str | None
    repository: str | None


class GetSessionResponse(BaseModel):
    session: SessionDTO
    runs: list[RunDTO]
    events: list[SessionTimelineEntryDTO]


class ListSessionEventsResponse(BaseModel):
    events: list[SessionTimelineEntryDTO]
