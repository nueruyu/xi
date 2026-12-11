import asyncio
from typing import TypeVar
from uuid import uuid4

from agent import Agent, AgentRequest, ModelUsage

from ...application.run import InferenceUsageRecord, RunObservationService
from ...domain.run import RunId
from ..agent_usage import UsageObserver, UsageRecordingError, model_usage

_T = TypeVar("_T")
_SUMMARY_ATTEMPTS = 2
_RETRY_DELAY_SECONDS = 0.5


async def run_summary_inference(
    agent: Agent,
    observations: RunObservationService,
    run_id: RunId,
    purpose: str,
    content: str,
    instructions: str,
    *,
    output_type: type[_T],
) -> _T:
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
            return await agent.run(
                AgentRequest(inference_id, inference_id, content, instructions),
                output_type=output_type,
                observer=UsageObserver(observe),
                stream_events=False,
            )
        except UsageRecordingError:
            raise
        except Exception:
            if attempt + 1 == _SUMMARY_ATTEMPTS:
                raise
            await asyncio.sleep(_RETRY_DELAY_SECONDS)
    raise AssertionError("Summary attempts exhausted.")
