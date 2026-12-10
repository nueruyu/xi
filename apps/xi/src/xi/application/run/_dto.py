from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ...domain.run import RunStatus
from ._metrics import AgentMetrics
from ._usage import SessionUsage, UsageBreakdown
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


class ListSessionRunsResponse(BaseModel):
    session_usage: SessionUsage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    runs: list[RunDTO]
    partial: bool = Field(default=False, exclude_if=lambda value: not value)
