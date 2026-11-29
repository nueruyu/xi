import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import Field, TypeAdapter
from pydantic_ai import FunctionToolset, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.background_tools import BackgroundTools

from ...application.run import (
    ToolCatalog,
    ToolExecutionView,
    ToolExecutor,
    ToolOperation,
    ToolOutputPreview,
)
from ...domain.exceptions import ConflictError
from ._tool_detail import tool_detail

WAIT_TOOL = "wait_tools"


_preview = TypeAdapter(ToolOutputPreview)


def _receipt(tool: ToolExecutionView) -> dict[str, object]:
    receipt: dict[str, object] = {
        "execution_id": tool.id.call_id,
        "tool": tool.name,
        "status": tool.state,
    }
    if tool.preview is not None:
        receipt["progress"] = _preview.dump_python(tool.preview, exclude_none=True)
    return receipt


def function_toolset(catalog: ToolCatalog) -> FunctionToolset[object]:
    toolset: FunctionToolset[object] = FunctionToolset(
        instructions=catalog.instructions
    )
    for operation, handler in catalog:
        toolset.add_function(
            handler, name=operation.name, metadata={"xi_operation": operation}
        )
    return toolset


def wait_toolset(executions: ToolExecutor) -> FunctionToolset[object]:
    tools: FunctionToolset[object] = FunctionToolset()

    @tools.tool_plain(name=WAIT_TOOL, metadata={"xi_wait": True})
    async def wait_tools(
        execution_ids: list[str] | None = None,
        timeout_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
        | None = None,
    ) -> list[dict[str, object]]:
        """Wait for any selected execution, or any active one if IDs are omitted. Zero checks immediately. Results arrive automatically."""
        try:
            return [
                _receipt(tool)
                for tool in await executions.wait_for_any(
                    execution_ids, timeout_seconds
                )
            ]
        except ConflictError as error:
            raise ToolFailed(str(error)) from error

    return tools


@dataclass(kw_only=True)
class TimedToolExecution(BackgroundTools[object]):
    executions: ToolExecutor
    accepted: set[str]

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
        metadata = tool_def.metadata or {}
        if metadata.get("xi_wait") is True:
            return await handler(args)
        operation = metadata.get("xi_operation")
        if not isinstance(operation, ToolOperation):
            raise ToolFailed("The tool has no registered operation.")

        try:
            execution = await self.executions.submit(
                call.tool_call_id,
                operation,
                tool_detail(call.args),
                lambda: handler(args),
                describe_result=tool_detail,
            )
        except ConflictError as error:
            raise ToolFailed(str(error)) from error
        self.accepted.add(call.tool_call_id)
        if not execution.pending:
            return await self.executions.take_result(call.tool_call_id)

        # Hand off the original task. The harness owns result delivery, retries
        # and waiting for live tools if the model tries to finish the run.
        caller = asyncio.current_task()
        inline = False

        async def resume(_: dict[str, Any]) -> object:
            nonlocal inline
            inline = asyncio.current_task() is caller
            return await self.executions.take_result(call.tool_call_id)

        result = await super().wrap_tool_execute(
            ctx, call=call, tool_def=tool_def, args=args, handler=resume
        )
        # The SDK keeps explicitly sequential tools in the foreground.
        if inline:
            return result
        return _receipt(execution)
