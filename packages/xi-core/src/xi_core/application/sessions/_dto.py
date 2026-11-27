from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ...domain.session import RunStatus


class CreateSessionRequest(BaseModel):
    environment_id: str
    title: str = Field(default="New session", min_length=1, max_length=200)


class SendMessageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    publication: Literal["none", "push", "pull_request"] = "none"


class SendFollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)


class SessionDTO(BaseModel):
    id: str
    environment_id: str
    environment_name: str
    repositories: list[str]
    title: str
    created_at: str
    deleting: bool


class RunDTO(BaseModel):
    id: str
    prompt: str
    publication: Literal["none", "push", "pull_request"]
    status: RunStatus
    created_at: str


class RunEventDTO(BaseModel):
    id: int
    run_id: str
    kind: str
    text: str
    detail: str | None
    repository: str | None


class CreateSessionResponse(BaseModel):
    session: SessionDTO


class ListSessionsResponse(BaseModel):
    sessions: list[SessionDTO]


class GetSessionResponse(BaseModel):
    session: SessionDTO
    runs: list[RunDTO]
    events: list[RunEventDTO]


class SendMessageResponse(BaseModel):
    run: RunDTO


class ListSessionEventsResponse(BaseModel):
    events: list[RunEventDTO]
