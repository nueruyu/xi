import asyncio
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import Field, TypeAdapter
from pydantic_ai import FunctionToolset, RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from pydantic_ai_harness.background_tools import BackgroundTools

from ...application.tool_execution import (
    ListToolExecutions,
    SubmitToolExecution,
    ToolExecutionRuntime,
    ToolRegistration,
    WaitForToolExecutions,
)
from ...domain.exceptions import ConflictError
from ...domain.run import RunId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolConcurrency,
    ToolExecution,
    ToolExecutionId,
)
from ._tool_detail import tool_detail

_preview = TypeAdapter(ProcessOutput)
_execution_id: ContextVar[ToolExecutionId] = ContextVar("tool_execution_id")


def current_execution_id() -> ToolExecutionId:
    return _execution_id.get()


def _receipt(tool: ToolExecution) -> dict[str, object]:
    receipt: dict[str, object] = {
        "execution_id": tool.id.value,
        "tool": tool.name,
        "status": tool.state,
    }
    if tool.preview is not None:
        receipt["progress"] = _preview.dump_python(tool.preview, exclude_none=True)
    return receipt


def register_tool(
    toolset: FunctionToolset[object],
    name: str,
    handler: Callable[..., object],
    *,
    concurrency: ToolConcurrency,
) -> None:
    registration = ToolRegistration(name, ToolConcurrency(concurrency))
    toolset.add_function(handler, name=name, metadata={"xi_registration": registration})


def execution_controls(
    run_id: RunId, listing: ListToolExecutions, wait: WaitForToolExecutions
) -> FunctionToolset[object]:
    tools: FunctionToolset[object] = FunctionToolset()

    @tools.tool_plain(metadata={"xi_control": True})
    async def get_tool_status(execution_id: str) -> dict[str, object]:
        """Return the current status and available progress for one execution in this run."""
        try:
            [tool] = await wait.execute(run_id, [execution_id], 0)
        except ConflictError as error:
            raise ToolFailed(str(error)) from error
        return _receipt(tool)

    @tools.tool_plain(metadata={"xi_control": True})
    async def list_tool_executions() -> list[dict[str, object]]:
        """List this run's tool executions with their IDs, statuses and available progress."""
        return [_receipt(tool) for tool in await listing.execute(run_id)]

    @tools.tool_plain(metadata={"xi_control": True})
    async def wait_tools(
        execution_ids: list[str] | None = None,
        timeout_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
        | None = None,
    ) -> list[dict[str, object]]:
        """Wait for any selected execution, or any active one if IDs are omitted. Zero checks immediately. Results arrive automatically."""
        try:
            return [
                _receipt(tool)
                for tool in await wait.execute(run_id, execution_ids, timeout_seconds)
            ]
        except ConflictError as error:
            raise ToolFailed(str(error)) from error

    return tools


@dataclass(kw_only=True)
class TimedToolExecution(BackgroundTools[object]):
    run_id: RunId
    submit: SubmitToolExecution
    tasks: ToolExecutionRuntime
    accepted: set[str]

    def get_instructions(self) -> str:
        return (
            "A slow tool returns a receipt with an execution_id and its current status. "
            "Use that execution_id with get_tool_status or wait_tools. "
            "Use list_tool_executions to see the executions in this run. "
            "Continue independent work while a tool runs. Its result arrives automatically "
            "for the original tool call. Do not restart a pending operation."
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
        if metadata.get("xi_control") is True:
            return await handler(args)
        registration = metadata.get("xi_registration")
        if not isinstance(registration, ToolRegistration):
            raise ToolFailed("The tool has no xi registration.")

        async def execute(execution_id: ToolExecutionId) -> Any:
            token = _execution_id.set(execution_id)
            try:
                return await handler(args)
            finally:
                _execution_id.reset(token)

        try:
            execution = await self.submit.execute(
                self.run_id,
                call.tool_call_id,
                registration,
                tool_detail(call.args),
                execute,
                describe_result=tool_detail,
            )
        except ConflictError as error:
            raise ToolFailed(str(error)) from error
        self.accepted.add(call.tool_call_id)
        if not execution.pending:
            return await self.tasks.take_result(execution.id)

        # Hand off the original task. The harness owns result delivery, retries
        # and waiting for live tools if the model tries to finish the run.
        caller = asyncio.current_task()
        inline = False

        async def resume(_: dict[str, Any]) -> object:
            nonlocal inline
            inline = asyncio.current_task() is caller
            return await self.tasks.take_result(execution.id)

        result = await super().wrap_tool_execute(
            ctx, call=call, tool_def=tool_def, args=args, handler=resume
        )
        # The SDK keeps explicitly sequential tools in the foreground.
        if inline:
            return result
        return _receipt(execution)
