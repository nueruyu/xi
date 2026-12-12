from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ...domain.run import ModelProfile, RunStatus
from ._metrics import AgentMetrics
from ._usage import UsageBreakdown
from ._view import RunView


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)
    submission_id: UUID | None = None
    model_profile: ModelProfile = ModelProfile.MEDIUM


class SendFollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=100_000)
    submission_id: UUID | None = None


class FollowUpDTO(BaseModel):
    prompt_ref: str | None = Field(default=None, exclude_if=lambda v: v is None)
    id: str
    prompt: str
    delivered: bool


class RunSummaryDTO(BaseModel):
    title: str
    content: str


class RunDTO(BaseModel):
    usage: UsageBreakdown | None = Field(default=None, exclude_if=lambda v: v is None)
    metrics: AgentMetrics | None = Field(default=None, exclude_if=lambda v: v is None)
    prompt_ref: str | None = Field(default=None, exclude_if=lambda v: v is None)
    summary: RunSummaryDTO | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    id: str
    prompt: str
    status: RunStatus
    model_profile: ModelProfile
    created_at: str
    follow_ups: list[FollowUpDTO]


class SendMessageResponse(BaseModel):
    run: RunDTO


def run_dto(run: RunView) -> RunDTO:
    return RunDTO(
        usage=run.usage,
        metrics=run.metrics,
        summary=RunSummaryDTO(title=run.summary.title, content=run.summary.content)
        if run.summary is not None
        else None,
        id=run.id.value,
        prompt=run.prompt,
        prompt_ref=run.prompt_ref.value if run.prompt_ref else None,
        status=run.status,
        model_profile=run.model_profile,
        created_at=run.created_at,
        follow_ups=[
            FollowUpDTO(
                id=entry.id.value,
                prompt=entry.prompt,
                delivered=entry.delivered,
                prompt_ref=entry.prompt_ref.value if entry.prompt_ref else None,
            )
            for entry in run.follow_ups
        ],
    )
