import asyncio
from typing import Annotated
from uuid import uuid4

from agent import Agent, AgentRequest, ModelUsage
from agent_context import Summary
from pydantic import AfterValidator, BaseModel, Field, create_model

from ...application.run import InferenceUsageRecord, RunObservationService
from ...domain.run import RunId
from ..agent_usage import UsageObserver, UsageRecordingError, model_usage

_SUMMARY_ATTEMPTS = 2
_RETRY_DELAY_SECONDS = 0.5


class _SummaryOutput(BaseModel):
    title: str
    content: str


def _summary_output_type(
    max_title_chars: int, max_summary_bytes: int
) -> type[_SummaryOutput]:
    def require_nonblank(value: str) -> str:
        if not value.strip():
            raise ValueError("The summary field must not be blank.")
        return value

    def require_single_line(value: str) -> str:
        lines = value.splitlines()
        if len(lines) != 1 or value != lines[0]:
            raise ValueError("The summary title must be a single line.")
        return value

    def require_summary_bytes(value: str) -> str:
        if len(value.encode("utf-8")) > max_summary_bytes:
            raise ValueError(
                f"The summary must not exceed {max_summary_bytes} UTF-8 bytes."
            )
        return value

    return create_model(
        f"SummaryOutput_{max_title_chars}_{max_summary_bytes}",
        __base__=_SummaryOutput,
        title=(
            Annotated[
                str,
                Field(min_length=1, max_length=max_title_chars),
                AfterValidator(require_nonblank),
                AfterValidator(require_single_line),
            ],
            ...,
        ),
        content=(
            Annotated[
                str,
                Field(min_length=1, max_length=max_summary_bytes),
                AfterValidator(require_nonblank),
                AfterValidator(require_summary_bytes),
            ],
            ...,
        ),
    )


async def generate_summary(
    agent: Agent,
    observations: RunObservationService,
    run_id: RunId,
    purpose: str,
    content: str,
    instructions: str,
    *,
    max_title_chars: int,
    max_summary_bytes: int,
) -> Summary:
    for attempt in range(_SUMMARY_ATTEMPTS):
        inference_id = uuid4().hex

        async def observe(usage: ModelUsage, identifier: str = inference_id) -> None:
            try:
                await observations.record(
                    run_id,
                    InferenceUsageRecord(identifier, purpose, model_usage(usage)),
                )
            except Exception as error:
                raise UsageRecordingError(
                    "Could not record summary inference usage."
                ) from error

        try:
            result = await agent.run(
                AgentRequest(inference_id, inference_id, content, instructions),
                output_type=_summary_output_type(max_title_chars, max_summary_bytes),
                observer=UsageObserver(observe),
                stream_events=False,
            )
            return Summary(result.title, result.content)
        except UsageRecordingError:
            raise
        except Exception:
            if attempt + 1 == _SUMMARY_ATTEMPTS:
                raise
            await asyncio.sleep(_RETRY_DELAY_SECONDS)
    raise AssertionError("Summary attempts exhausted.")
