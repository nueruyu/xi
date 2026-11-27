from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ...domain.run import RunStatus
from ._view import RunView


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)
    submission_id: UUID | None = None


class SendFollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)
    submission_id: UUID | None = None


class FollowUpDTO(BaseModel):
    id: str
    prompt: str
    delivered: bool


class RunDTO(BaseModel):
    id: str
    prompt: str
    status: RunStatus
    created_at: str
    follow_ups: list[FollowUpDTO]


class SendMessageResponse(BaseModel):
    run: RunDTO


def run_dto(run: RunView) -> RunDTO:
    return RunDTO(
        id=run.id.value,
        prompt=run.prompt,
        status=run.status,
        created_at=run.created_at,
        follow_ups=[
            FollowUpDTO(
                id=entry.id.value,
                prompt=entry.prompt,
                delivered=entry.delivered,
            )
            for entry in run.follow_ups
        ],
    )
