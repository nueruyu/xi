from collections.abc import Callable, Sequence
from typing import Any, TypeVar, overload

from ._cancellation import complete_before_cancellation
from ._config import AgentConfig
from ._observer import AgentObserver
from ._prompt import UserPromptReceiver
from ._pydantic import PydanticAgentRunner
from ._request import AgentRequest
from ._result import AgentResult
from ._tools import ToolExecutionControls, ToolExecutionManager

_T = TypeVar("_T")


class Agent:
    """Execute a model-driven task with optional tools and additional input."""

    def __init__(self, config: AgentConfig) -> None:
        self._runner = PydanticAgentRunner(config)

    @overload
    async def run(
        self,
        request: AgentRequest,
        *,
        output_type: type[_T],
        tools: Sequence[Callable[..., Any]] = (),
        observer: AgentObserver,
        prompt_receiver: UserPromptReceiver | None = None,
        stream_events: bool = True,
    ) -> AgentResult[_T]: ...

    @overload
    async def run(
        self,
        request: AgentRequest,
        *,
        tools: Sequence[Callable[..., Any]] = (),
        observer: AgentObserver,
        prompt_receiver: UserPromptReceiver | None = None,
        stream_events: bool = True,
    ) -> AgentResult[str]: ...

    async def run(
        self,
        request: AgentRequest,
        *,
        output_type: type[object] = str,
        tools: Sequence[Callable[..., Any]] = (),
        observer: AgentObserver,
        prompt_receiver: UserPromptReceiver | None = None,
        stream_events: bool = True,
    ) -> AgentResult[object]:
        if not stream_events and (tools or prompt_receiver is not None):
            raise ValueError("Tools and additional prompts require streamed events.")
        executions = ToolExecutionManager(observer) if tools else None
        controls = ToolExecutionControls(executions).functions() if executions else ()
        try:
            return await self._runner.run(
                request,
                tools,
                controls,
                observer,
                prompt_receiver,
                executions,
                output_type=output_type,
                stream_events=stream_events,
            )
        finally:
            if executions is not None:
                await complete_before_cancellation(executions.close())
