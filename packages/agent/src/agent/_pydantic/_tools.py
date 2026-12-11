import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

from pydantic_ai import RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart, ToolReturn
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.background_tools import BackgroundTools

from .._tools import (
    TOOL_EXECUTION_INSTRUCTIONS,
    ToolExecutionManager,
    execution_status,
)
from ..exceptions import ToolError


@dataclass(kw_only=True)
class PydanticToolAdapter(BackgroundTools[object]):
    manager: ToolExecutionManager
    accepted: set[str]
    control_names: frozenset[str]
    internal_names: frozenset[str] = frozenset()

    def get_instructions(self) -> str:
        return TOOL_EXECUTION_INSTRUCTIONS

    async def wrap_tool_execute(
        self,
        ctx: RunContext[object],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: dict[str, Any],
        handler: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        if call.tool_name in self.internal_names:
            return await handler(args)
        control = call.tool_name in self.control_names

        async def invoke() -> object:
            value = await handler(args)
            if isinstance(value, ToolReturn):
                return cast(ToolReturn[object], value).return_value
            return value

        try:
            id = await self.manager.submit(
                call.tool_name, call.tool_call_id, call.args, invoke, control=control
            )
        except ToolError as error:
            raise ToolFailed(str(error)) from error
        self.accepted.add(call.tool_call_id)

        async def result() -> object:
            try:
                return await self.manager.result(id)
            except ToolError as error:
                raise ToolFailed(str(error)) from error

        if await self.manager.wait_for_initial_result(id):
            return await result()

        execution = self.manager.get(id)
        caller = asyncio.current_task()
        inline = False

        async def resume(_: dict[str, Any]) -> object:
            nonlocal inline
            inline = asyncio.current_task() is caller
            return await result()

        received = await super().wrap_tool_execute(
            ctx, call=call, tool_def=tool_def, args=args, handler=resume
        )
        return received if inline else execution_status(execution)
