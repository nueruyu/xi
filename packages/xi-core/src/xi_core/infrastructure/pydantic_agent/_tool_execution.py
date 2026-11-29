import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import Field
from pydantic_ai import FunctionToolset, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.background_tools import BackgroundTools

from ...application.run import Observe, ToolError, ToolExecutions, ToolOutput
from ._stream import tool_detail

_INITIAL_WAIT_SECONDS = 10.0
WAIT_TOOL = "wait_tools"


def wait_toolset(executions: ToolExecutions) -> FunctionToolset[object]:
    tools: FunctionToolset[object] = FunctionToolset()

    @tools.tool_plain(name=WAIT_TOOL)
    async def wait_tools(
        execution_ids: list[str] | None = None,
        timeout_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
        | None = None,
    ) -> list[dict[str, object]]:
        """Wait for any selected execution, or any active one if IDs are omitted. Zero checks immediately. Results arrive automatically."""
        try:
            return await executions.wait(execution_ids, timeout_seconds)
        except ValueError as error:
            raise ToolFailed(str(error)) from error

    return tools


@dataclass(kw_only=True)
class TimedToolExecution(BackgroundTools[object]):
    executions: ToolExecutions
    observe: Observe
    _workspace_lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)

    def get_instructions(self) -> str:
        return (
            "Each tool call has an execution ID (its tool call ID). A slow tool returns its execution ID and status. "
            "Its result arrives automatically with the same ID. Continue independent work, report progress, "
            "or use wait_tools to wait for any selected execution. Do not restart a pending operation."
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
        if call.tool_name == WAIT_TOOL:
            return await handler(args)

        async def execute() -> object:
            try:
                # Commands and mutations share a checkout and its GitHub relay.
                mutates = (tool_def.metadata or {}).get("mutates_workspace")
                async with self.executions.acquire(
                    call.tool_call_id, self._workspace_lock if mutates else None
                ):
                    result = await handler(args)
            except asyncio.CancelledError:
                await self.observe(
                    ToolError(
                        call.tool_name,
                        "Tool execution was cancelled.",
                        call.tool_call_id,
                    )
                )
                raise
            except Exception as error:
                await self.observe(
                    ToolError(
                        call.tool_name,
                        str(error) or type(error).__name__,
                        call.tool_call_id,
                    )
                )
                raise
            await self.observe(
                ToolOutput(call.tool_name, tool_detail(result), call.tool_call_id)
            )
            return result

        try:
            execution, task = self.executions.start(
                call.tool_call_id, call.tool_name, execute
            )
        except ValueError as error:
            raise ToolFailed(str(error)) from error
        done, _ = await asyncio.wait({task}, timeout=_INITIAL_WAIT_SECONDS)
        if done:
            return task.result()

        # Hand off the original task. The harness owns result delivery, retries
        # and waiting for live tools if the model tries to finish the run.
        caller = asyncio.current_task()
        inline = False

        async def resume(_: dict[str, Any]) -> object:
            nonlocal inline
            inline = asyncio.current_task() is caller
            return await task

        result = await super().wrap_tool_execute(
            ctx, call=call, tool_def=tool_def, args=args, handler=resume
        )
        # The SDK keeps explicitly sequential tools in the foreground.
        if inline:
            return result
        return execution.status()
