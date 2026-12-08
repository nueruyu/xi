from collections.abc import Awaitable, Callable
from typing import TypeVar

from pydantic_ai import Agent as PydanticAgent
from pydantic_ai.models import Model

from .._cancellation import complete_before_cancellation
from .._config import AgentConfig
from ..events import AgentUsage
from ._settings import model_settings
from ._usage import PydanticUsageMeter

_T = TypeVar("_T")
_UNMEASURED_USAGE = AgentUsage(
    0, 0, 0, 0, 0, 0, 0, None, cost_incomplete=True, usage_incomplete=True
)


class StructuredInference:
    """Typed model inference without agent tools or a conversation lifecycle."""

    def __init__(self, config: AgentConfig) -> None:
        self._model: str | Model = config.model
        self._settings = model_settings(config)

    async def infer(
        self,
        output_type: type[_T],
        prompt: str,
        *,
        instructions: str,
        observe: Callable[[AgentUsage], Awaitable[None]],
    ) -> _T:
        meter = PydanticUsageMeter(observe)
        agent = PydanticAgent(
            self._model,
            output_type=output_type,
            model_settings=self._settings,
            capabilities=[meter.hooks()],
            defer_model_check=True,
        )
        # An attempted inference with no reported measurements is not free.
        await observe(_UNMEASURED_USAGE)
        try:
            result = await agent.run(
                prompt, instructions=instructions, usage=meter.usage
            )
            return result.output
        finally:
            await complete_before_cancellation(meter.finish(measure_history=False))
