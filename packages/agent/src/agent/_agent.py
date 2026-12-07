from collections.abc import Callable, Sequence
from typing import Any

from ._cancellation import complete_before_cancellation
from ._config import AgentConfig
from ._observer import AgentObserver
from ._prompt import UserPromptReceiver
from ._pydantic import PydanticAgentRunner
from ._request import AgentRequest
from ._tools import ToolExecutionControls, ToolExecutionManager


class Agent:
    """Execute a model-driven agent with application-provided tools and input."""

    def __init__(self, config: AgentConfig) -> None:
        self._runner = PydanticAgentRunner(config)

    async def run(
        self,
        request: AgentRequest,
        *,
        tools: Sequence[Callable[..., Any]],
        observer: AgentObserver,
        prompt_receiver: UserPromptReceiver,
    ) -> str:
        executions = ToolExecutionManager(observer)
        controls = ToolExecutionControls(executions)
        try:
            return await self._runner.run(
                request,
                tools,
                controls.functions(),
                observer,
                prompt_receiver,
                executions,
            )
        finally:
            await complete_before_cancellation(executions.close())
