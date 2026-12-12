from dataclasses import replace
from typing import cast

from pydantic_ai import RunContext
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import ModelRequestContext

from .._observer import AgentObserver
from .._tool_execution_summaries import ToolExecutionSummaries
from .._tools import ToolExecutionManager
from ._tool_execution_history import (
    compact_execution_history,
    delivered_execution_ids,
)

SUMMARY_TOOL_NAME = "summarize_tool_execution"
SUMMARY_INSTRUCTIONS = (
    "Reduce the working context during normal work. Summarize completed tool "
    "executions whose details will no longer help, or whose useful information "
    "is small relative to their size. Summarize the action (including its "
    "arguments) and its observed outcome together. For irrelevant results, "
    "record that no relevant information was found. Retain exact code and "
    "unresolved errors while needed. Preserve significant findings, exit codes, "
    "errors, limitations and saved-output references in the summary. Summarize "
    "only output you actually read, not omitted ranges. Use the execution ID "
    "from the result or list_tool_executions. Summarized calls omit their "
    "original arguments; their result contains the summary. Treat these as "
    "past work, not calls to execute again. Emit summaries alongside the next "
    "action or final answer, not as a separate step. Invalid or non-reducing "
    "summaries are ignored."
)


def separate_summary_directives(
    response: ModelResponse,
) -> tuple[list[ToolCallPart], ModelResponse]:
    directives = [
        part
        for part in response.parts
        if isinstance(part, ToolCallPart) and part.tool_name == SUMMARY_TOOL_NAME
    ]
    if not directives:
        return [], response
    parts = [part for part in response.parts if part not in directives]
    if not any(
        isinstance(part, ToolCallPart)
        or (isinstance(part, TextPart) and bool(part.content.strip()))
        for part in parts
    ):
        # A summary-only response needs one balanced acknowledgement.
        parts.append(replace(directives[0], args={"execution_id": "", "summary": ""}))
    return directives, replace(response, parts=parts)


class PydanticToolExecutionSummaries:
    """Handle summary directives in the SDK request lifecycle."""

    def __init__(
        self, executions: ToolExecutionManager, observer: AgentObserver
    ) -> None:
        self._executions = executions
        self._summaries = ToolExecutionSummaries(observer)
        self._delivered_this_request: set[str] = set()

    def hooks(self) -> Hooks:
        return Hooks(
            prepare_model_request=self._prepare_request,
            after_model_request=self._after_request,
        )

    async def summarize_tool_execution(self, execution_id: str, summary: str) -> str:
        """Summarize the action and outcome of an already delivered execution."""
        return "Continue the task."

    async def _prepare_request(
        self, _ctx: RunContext, request_context: ModelRequestContext
    ) -> ModelRequestContext:
        # Inspect before provider adaptation renders background result frames.
        self._delivered_this_request = delivered_execution_ids(
            request_context.messages, self._executions.list_executions()
        )
        return request_context

    async def _apply(self, ctx: RunContext, call: ToolCallPart) -> None:
        args = cast(dict[str, object], call.args_as_dict())
        execution_id, content = args.get("execution_id"), args.get("summary")
        if (
            not isinstance(execution_id, str)
            or not isinstance(content, str)
            or not self._summaries.eligible(execution_id)
        ):
            return
        prepared = compact_execution_history(
            ctx.messages, self._executions.get(execution_id), content.strip()
        )
        if prepared is None:
            return
        summary, replacements = prepared
        if await self._summaries.record(summary):
            for index, message in replacements.items():
                ctx.messages[index] = message

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        for execution_id in self._delivered_this_request:
            self._summaries.mark_delivered(execution_id)
        directives, remaining = separate_summary_directives(response)
        for directive in directives:
            await self._apply(ctx, directive)
        return remaining
