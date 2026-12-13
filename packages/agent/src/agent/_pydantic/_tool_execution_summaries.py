import logging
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
SUMMARY_INSTRUCTIONS = """# Tool execution summarization

Actively manage the working context during normal work.

- After receiving completed tool results, evaluate whether the original
  arguments and outputs are still needed. Revisit earlier results as work
  progresses. Do not wait until the context is full.
- Call summarize_tool_execution as soon as details are no longer useful or
  useful information is small relative to the original size. Prioritize verbose
  output, completed investigations, and resolved errors.
- Summarize the action (including its arguments) and observed outcome together.
  Preserve significant findings, exit codes, errors, limitations and saved-output
  references. For irrelevant results, record that no relevant information was
  found. Summarize only what you actually read, not omitted output ranges.
- Retain exact code, unresolved errors, and other details still needed. Do not
  summarize already concise, useful results merely for the sake of summarization.
- Use the execution ID from the result or list_tool_executions. Summarized calls
  omit their original arguments; their result contains the summary. Treat these
  as past work, not calls to execute again.
- Emit summary directives alongside the next action or final answer, not as a
  separate step. Do not delay the task to summarize. Invalid or non-reducing
  summaries are ignored."""

_log = logging.getLogger(__name__)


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
        self,
        executions: ToolExecutionManager,
        observer: AgentObserver,
        *,
        run_id: str,
    ) -> None:
        self._run_id = run_id
        self._executions = executions
        self._summaries = ToolExecutionSummaries(observer, run_id=run_id)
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

    async def _apply(self, ctx: RunContext, call: ToolCallPart) -> bool:
        args = cast(dict[str, object], call.args_as_dict())
        execution_id, content = args.get("execution_id"), args.get("summary")
        if not isinstance(execution_id, str) or not isinstance(content, str):
            _log.debug(
                "tool_summary.rejected run_id=%s execution_id=%s reason=invalid_arguments",
                self._run_id,
                execution_id if isinstance(execution_id, str) else None,
            )
            return False
        reason = self._summaries.ineligibility_reason(execution_id)
        if reason is not None:
            _log.debug(
                "tool_summary.rejected run_id=%s execution_id=%s reason=%s",
                self._run_id,
                execution_id,
                reason,
            )
            return False
        prepared = compact_execution_history(
            ctx.messages, self._executions.get(execution_id), content.strip()
        )
        if prepared is None:
            _log.debug(
                "tool_summary.rejected run_id=%s execution_id=%s "
                "reason=history_not_compactable",
                self._run_id,
                execution_id,
            )
            return False
        summary, replacements = prepared
        if not await self._summaries.record(summary):
            return False
        for index, message in replacements.items():
            ctx.messages[index] = message
        return True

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
        accepted = 0
        for directive in directives:
            if await self._apply(ctx, directive):
                accepted += 1
        _log.debug(
            "tool_summary.inference run_id=%s newly_delivered=%d "
            "directives=%d accepted=%d rejected=%d",
            self._run_id,
            len(self._delivered_this_request),
            len(directives),
            accepted,
            len(directives) - accepted,
        )
        return remaining
