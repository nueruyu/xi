import asyncio
from collections.abc import Awaitable, Callable
from uuid import uuid4

from agent import Agent, AgentConfig, AgentRequest, ModelUsage
from agent_context import Summary

from ...application.run import ExecutionObservation, InferenceUsageRecord
from ...domain.run import RunId
from ..agent_usage import ObserveUsage, UsageObserver, UsageRecordingError, model_usage

_SUMMARY_ATTEMPTS = 2
_RETRY_DELAY_SECONDS = 0.5

SummaryInference = Callable[[str, str, ObserveUsage], Awaitable[Summary]]


def summary_inference(config: AgentConfig) -> SummaryInference:
    agent = Agent(config)

    async def generate(
        content: str, instructions: str, observe: ObserveUsage
    ) -> Summary:
        invocation_id = uuid4().hex
        return await agent.run(
            AgentRequest(invocation_id, invocation_id, content, instructions),
            output_type=Summary,
            observer=UsageObserver(observe),
            stream_events=False,
        )

    return generate


async def infer_summary(
    infer: SummaryInference,
    record: Callable[[RunId, ExecutionObservation], Awaitable[None]],
    run_id: RunId,
    purpose: str,
    content: str,
    instructions: str,
) -> Summary:
    for attempt in range(_SUMMARY_ATTEMPTS):
        inference_id = uuid4().hex

        async def observe(usage: ModelUsage, identifier: str = inference_id) -> None:
            try:
                await record(
                    run_id,
                    InferenceUsageRecord(identifier, purpose, model_usage(usage)),
                )
            except Exception as error:
                raise UsageRecordingError(
                    "Could not record summary inference usage."
                ) from error

        try:
            return await infer(content, instructions, observe)
        except UsageRecordingError:
            raise
        except Exception:
            if attempt + 1 == _SUMMARY_ATTEMPTS:
                raise
            await asyncio.sleep(_RETRY_DELAY_SECONDS)
    raise AssertionError("Summary attempts exhausted.")
