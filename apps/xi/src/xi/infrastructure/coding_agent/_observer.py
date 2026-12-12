import asyncio
import logging
from collections.abc import Callable
from typing import assert_never

from agent import AgentMetrics as RuntimeMetrics
from agent import AgentObserver
from agent import GenerationPreview as AgentPreview
from agent import ModelUsage as RuntimeUsage
from agent.events import (
    AgentEvent,
    ModelRequestActivity,
    ReasoningGenerated,
    TextGenerated,
    ToolCallRejected,
    ToolExecutionFinished,
    ToolExecutionProgress,
    ToolExecutionQueued,
    ToolExecutionStarted,
    UserPromptDelivered,
)
from agent.events import ToolExecutionSummarized as RuntimeToolExecutionSummarized

from ...application import TransactionScope
from ...application.run import (
    EXECUTION_PURPOSE,
    AcknowledgeInstructionDelivery,
    AgentInference,
    AgentReasoning,
    AgentText,
    ExecutionObservation,
    GenerationPreview,
    InferenceUsageRecord,
    ModelToolResponse,
    RecordObservation,
    RunObservation,
    ToolCall,
    ToolExecutionSummarized,
    ToolFinished,
    ToolProgress,
    ToolStarted,
)
from ...domain.exceptions import ConflictError
from ...domain.run import InstructionId, OutputId, RunId, RunRepository
from ...domain.session import SessionId
from ...domain.tool_execution import (
    ProcessOutput,
    ToolExecutionId,
    ToolExecutionSummary,
)
from ..agent_usage import agent_metrics, model_usage
from ._tool_detail import tool_detail

_log = logging.getLogger(__name__)


def _detail(value: object) -> str:
    try:
        return tool_detail(value)
    except Exception as error:
        _log.warning("Tool result formatting failed (%s)", type(error).__name__)
        return "Tool completed. Result details were unavailable."


def _observation(run_id: RunId, event: AgentEvent) -> ExecutionObservation:
    match event:
        case TextGenerated(text, output_id):
            return AgentText(
                text, OutputId(output_id) if output_id is not None else None
            )
        case ReasoningGenerated(text):
            return AgentReasoning(text)
        case ModelRequestActivity(state):
            return AgentInference(state)
        case RuntimeUsage():
            return InferenceUsageRecord(
                run_id.value, EXECUTION_PURPOSE, model_usage(event)
            )
        case RuntimeMetrics():
            return agent_metrics(event)
        case ToolExecutionQueued(id, call_id, name, arguments):
            return ToolCall(name, tool_detail(arguments), call_id, ToolExecutionId(id))
        case ToolExecutionStarted(id, call_id, name):
            return ToolStarted(name, call_id, ToolExecutionId(id))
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
        case ToolExecutionFinished(id, call_id, name, outcome, result):
            return ToolFinished(
                call_id, name, outcome, _detail(result), ToolExecutionId(id)
            )
        case RuntimeToolExecutionSummarized(
            id, call_id, name, content, original_bytes, summary_bytes, metadata
        ):
            return ToolExecutionSummarized(
                ToolExecutionId(id),
                call_id,
                name,
                ToolExecutionSummary(content, original_bytes, summary_bytes, metadata),
            )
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
                if run is not None and run.stop_requested:
                    raise asyncio.CancelledError
                if run is None or run.status != "running":
                    raise ConflictError("Tools can only be launched by a running run.")
            await self._record(
                RunObservation(self._run_id, _observation(self._run_id, event))
            )

    def on_preview(self, preview: AgentPreview | None) -> None:
        if self._publish_preview is None:
            return
        self._publish_preview(
            self._session_id,
            GenerationPreview(
                preview.run_id,
                preview.text,
                preview.tool_name,
                preview.kind,
                preview.output_id,
            )
            if preview is not None
            else None,
        )
