from typing import cast

import pytest
from pydantic_ai import RunContext
from pydantic_ai.capabilities.abstract import AgentNode, NodeResult
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import ModelRequestContext
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage
from xi_core.application.run import ExecutionObservation, ModelUsage
from xi_core.infrastructure.pydantic_agent._usage import RunMeter


@pytest.mark.asyncio
async def test_run_meter_ignores_context_from_previous_run() -> None:
    observed: list[ModelUsage] = []

    async def observe(observation: ExecutionObservation) -> None:
        if isinstance(observation, ModelUsage):
            observed.append(observation)

    meter = RunMeter(observe)
    context = RunContext(
        deps=None,
        model=TestModel(profile={"context_window": 100}),
        usage=meter.usage,
        messages=[
            ModelResponse(
                parts=[],
                usage=RequestUsage(input_tokens=75, output_tokens=5),
                run_id="previous-run",
            )
        ],
        run_id="current-run",
    )
    await meter._step(
        context, node=cast(AgentNode, None), result=cast(NodeResult, None)
    )
    assert meter._peak_context_window_used is None

    context.messages.append(
        ModelResponse(
            parts=[],
            usage=RequestUsage(input_tokens=15, output_tokens=5),
            run_id="current-run",
        )
    )
    meter.usage.requests = 1
    meter.usage.input_tokens = 15
    meter.usage.output_tokens = 5
    await meter._step(
        context, node=cast(AgentNode, None), result=cast(NodeResult, None)
    )

    assert observed[-1].peak_context_window_used == pytest.approx(0.2)
    assert observed[-1].history_tokens_estimate is not None
    assert observed[-1].history_tokens_estimate > 0


@pytest.mark.asyncio
async def test_run_meter_records_partial_request_usage_on_final_persist() -> None:
    observed: list[ModelUsage] = []

    async def observe(observation: ExecutionObservation) -> None:
        if isinstance(observation, ModelUsage):
            observed.append(observation)

    meter = RunMeter(observe)
    context = RunContext(
        deps=None,
        model=TestModel(profile={"context_window": 100}),
        usage=meter.usage,
        run_id="current-run",
    )
    await meter._before_model_request(context, cast(ModelRequestContext, object()))

    # The SDK commits token usage for an interrupted stream before the agent's finally block.
    meter.usage.requests = 1
    meter.usage.input_tokens = 75
    meter.usage.output_tokens = 5
    await meter.persist()

    assert observed[-1].peak_context_window_used == pytest.approx(0.8)
