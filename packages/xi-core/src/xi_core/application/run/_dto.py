from pydantic import BaseModel, ConfigDict, Field

from ...domain.run import Run, RunStatus
from ._activity import ActivityEntry


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)


class SendFollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)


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


def run_dto(run: Run) -> RunDTO:
    return RunDTO(
        id=run.id.value,
        prompt=run.initial_instruction.prompt,
        status=run.status,
        created_at=run.created_at,
        follow_ups=[
            FollowUpDTO(
                id=entry.instruction.id.value,
                prompt=entry.instruction.prompt,
                delivered=entry.delivered,
            )
            for entry in run.live_inputs
        ],
    )


class ActivityDTO(BaseModel):
    id: int
    run_id: str
    kind: str
    text: str
    detail: str | None
    repository: str | None


def activity_dto(activity: ActivityEntry) -> ActivityDTO:
    return ActivityDTO(
        id=activity.id,
        run_id=activity.run_id.value,
        kind=activity.kind,
        text=activity.text,
        detail=activity.detail,
        repository=activity.repository,
    )
