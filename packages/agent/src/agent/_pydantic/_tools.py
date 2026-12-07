import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, cast

from pydantic import Field
from pydantic_ai import FunctionToolset, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart, ToolReturn
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.background_tools import BackgroundTools

from .._tools import ToolExecutionManager
from ..exceptions import ToolError

_INITIAL_WAIT_SECONDS = 10.0
_CONTROL_NAMES = frozenset({"get_tool_status", "list_tool_executions", "wait_tools"})


def execution_controls(manager: ToolExecutionManager) -> FunctionToolset[object]:
    tools: FunctionToolset[object] = FunctionToolset()

    @tools.tool_plain
    async def get_tool_status(execution_id: str) -> dict[str, object]:
        """Return the current status and available progress of one execution."""
        execution = manager.get(execution_id)
        if execution.control:
            raise ToolError("Unknown tool execution ID in this run.")
        return execution.receipt()

    @tools.tool_plain
    async def list_tool_executions() -> list[dict[str, object]]:
        """List this run's work with IDs, statuses and available progress."""
        return [execution.receipt() for execution in manager.list_executions()]

    @tools.tool_plain
    async def wait_tools(
        execution_ids: list[str] | None = None,
        timeout_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
        | None = None,
    ) -> list[dict[str, object]]:
        """Wait for any selected execution; zero checks immediately."""
        ids = (
            list(dict.fromkeys(execution_ids))
            if execution_ids is not None
            else [e.id for e in manager.list_executions() if e.pending]
        )
        if any(manager.get(id).control for id in ids):
            raise ToolError("Unknown tool execution ID in this run.")
        await manager.wait(ids, timeout_seconds)
        return [manager.get(id).receipt() for id in ids]

    return tools


def toolsets(
    functions: Sequence[Callable[..., Any]], manager: ToolExecutionManager
) -> list[FunctionToolset[object]]:
    return [FunctionToolset(functions), execution_controls(manager)]


@dataclass(kw_only=True)
class PydanticToolAdapter(BackgroundTools[object]):
    manager: ToolExecutionManager
    accepted: set[str]

    def get_instructions(self) -> str:
        return (
            "A slow tool returns a receipt with an execution_id and status. "
            "Use get_tool_status or wait_tools to inspect that execution. "
            "Use list_tool_executions to see this run's work. "
            "Continue independent work while a tool runs. Its result arrives "
            "automatically for the original tool call. Do not restart pending work."
        )

    async def wrap_tool_execute(
        self,
        ctx: RunContext[object],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: dict[str, Any],
        handler: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        control = call.tool_name in _CONTROL_NAMES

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

        if control:
            return await result()
        await self.manager.wait((id,), _INITIAL_WAIT_SECONDS)
        execution = self.manager.get(id)
        if not execution.pending:
            return await result()

        caller = asyncio.current_task()
        inline = False

        async def resume(_: dict[str, Any]) -> object:
            nonlocal inline
            inline = asyncio.current_task() is caller
            return await result()

        received = await super().wrap_tool_execute(
            ctx, call=call, tool_def=tool_def, args=args, handler=resume
        )
        return received if inline else execution.receipt()
