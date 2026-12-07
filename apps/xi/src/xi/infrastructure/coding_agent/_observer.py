import asyncio
import logging
from collections.abc import Callable
from typing import assert_never

from agent import AgentObserver
from agent import GenerationPreview as AgentPreview
from agent.events import (
    AgentEvent,
    AgentUsage,
    ReasoningGenerated,
    TextGenerated,
    ToolCallRejected,
    ToolExecutionFinished,
    ToolExecutionProgress,
    ToolExecutionQueued,
    ToolExecutionStarted,
    UserPromptDelivered,
)

from ...application import TransactionScope
from ...application.run import (
    AcknowledgeInstructionDelivery,
    AgentReasoning,
    AgentText,
    ExecutionObservation,
    GenerationPreview,
    ModelToolResponse,
    ModelUsage,
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolFinished,
    ToolProgress,
    ToolStarted,
)
from ...domain.exceptions import ConflictError
from ...domain.run import InstructionId, RunId, RunRepository
from ...domain.session import SessionId
from ...domain.tool_execution import ProcessOutput, ToolExecutionId
from ._tool_detail import tool_detail

_log = logging.getLogger(__name__)


def _detail(value: object) -> str:
    try:
        return tool_detail(value)
    except Exception as error:
        _log.warning("Tool result formatting failed (%s)", type(error).__name__)
        return "Tool completed. Result details were unavailable."


def _observation(event: AgentEvent) -> ExecutionObservation:
    match event:
        case TextGenerated(text):
            return AgentText(text)
        case ReasoningGenerated(text):
            return AgentReasoning(text)
        case AgentUsage():
            return ModelUsage(
                event.requests,
                event.tool_calls,
                event.input_tokens,
                event.output_tokens,
                event.cache_read_tokens,
                event.cache_write_tokens,
                event.reasoning_tokens,
                event.cost_usd,
                event.unmeasured_requests,
                event.peak_context_window_used,
                event.history_tokens_estimate,
            )
        case ToolExecutionQueued(id, call_id, name, arguments):
            return ToolCall(name, tool_detail(arguments), call_id, ToolExecutionId(id))
        case ToolExecutionStarted(_, call_id, name):
            return ToolStarted(name, call_id)
        case ToolExecutionProgress(_, call_id, name, data):
            stdout, stderr = data.get("stdout"), data.get("stderr")
            return ToolProgress(
                name,
                call_id,
                ProcessOutput(
                    stdout if isinstance(stdout, str) else None,
                    stderr if isinstance(stderr, str) else None,
                ),
            )
        case ToolExecutionFinished(_, call_id, name, outcome, result):
            return ToolFinished(call_id, name, outcome, _detail(result))
        case ToolCallRejected(call_id, name, arguments, reason):
            return ModelToolResponse(
                name, call_id, tool_detail(arguments), "failed", tool_detail(reason)
            )
        case UserPromptDelivered():
            raise ValueError("Prompt delivery is recorded on the Run.")
        case _:
            assert_never(event)


class XiAgentObserver(AgentObserver):
    def __init__(
        self,
        run_id: RunId,
        session_id: SessionId,
        runs: RunRepository,
        transaction: TransactionScope,
        record: RecordObservation,
        acknowledge: AcknowledgeInstructionDelivery,
        publish_preview: Callable[[SessionId, GenerationPreview | None], None]
        | None = None,
    ) -> None:
        self._run_id = run_id
        self._session_id = session_id
        self._runs = runs
        self._transaction = transaction
        self._record = record
        self._acknowledge = acknowledge
        self._publish_preview = publish_preview

    async def on_event(self, event: AgentEvent) -> None:
        if isinstance(event, UserPromptDelivered):
            await self._acknowledge.execute(
                self._run_id, InstructionId(event.prompt_id)
            )
            return
        async with self._transaction():
            if isinstance(event, (ToolExecutionQueued, ToolExecutionStarted)):
                run = await self._runs.get(self._run_id)
                if run is None or run.status != "running":
                    if isinstance(event, ToolExecutionStarted):
                        raise asyncio.CancelledError
                    raise ConflictError("Tools can only be launched by a running run.")
            await self._record(RunObservation(self._run_id, _observation(event)))

    def on_preview(self, preview: AgentPreview | None) -> None:
        if self._publish_preview is None:
            return
        self._publish_preview(
            self._session_id,
            GenerationPreview(
                preview.run_id, preview.text, preview.tool_name, preview.kind
            )
            if preview is not None
            else None,
        )
