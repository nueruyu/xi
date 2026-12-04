from collections.abc import AsyncIterable, Awaitable, Callable, Mapping
from typing import Literal, cast

from pydantic_ai import Agent, FunctionToolset, RunContext, UsageLimits
from pydantic_ai.capabilities import Hooks
from pydantic_ai.messages import (
    AgentStreamEvent,
    ModelResponse,
    ToolCallPart,
)
from pydantic_ai.models import Model, ModelRequestContext, infer_model_profile
from pydantic_ai.models.openai import (
    OpenAIResponsesModel,
    OpenAIResponsesModelSettings,
)
from pydantic_ai.profiles.openai import OpenAIModelProfile, OpenAIReasoningEffort
from pydantic_ai.result import AgentStream

from ...application.run import (
    AcknowledgeInstructionDelivery,
    AgentText,
    CodingAgent,
    GenerationPreview,
    InferenceRequest,
    ListPendingInstructions,
    ModelToolResponse,
    ModelUsage,
)
from ...application.tool_execution import (
    ListToolExecutions,
    SubmitToolExecution,
    ToolTaskService,
    WaitForToolExecutions,
)
from ...domain.run import InstructionId, RunId
from ...domain.session import SessionId
from ._generation_preview import StreamingResponsePreview
from ._history import PydanticStepHistory
from ._stream import observe_stream
from ._tool_execution import TimedToolExecution, execution_controls
from ._usage import RunMeter

_TOOL_CALL_LIMIT = 200
_OPENAI_REASONING_SUMMARY: Literal["auto"] = "auto"
_DEFAULT_OPENAI_REASONING_EFFORT: OpenAIReasoningEffort = "low"
_OPENAI_REASONING_EFFORT_ORDER: tuple[OpenAIReasoningEffort, ...] = (
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
)
_OPENAI_RESPONSES_PROVIDERS = frozenset(
    {"openai", "openai-responses", "azure-responses"}
)


def _openai_reasoning_settings(
    model: str | Model,
) -> OpenAIResponsesModelSettings | None:
    if isinstance(model, OpenAIResponsesModel):
        profile = model.profile
        existing_settings: Mapping[str, object] = model.settings or {}
    elif isinstance(model, str):
        provider, separator, _ = model.partition(":")
        if not separator or provider not in _OPENAI_RESPONSES_PROVIDERS:
            return None
        profile = cast(OpenAIModelProfile, infer_model_profile(model))
        existing_settings = {}
    else:
        return None

    if not profile.get("supports_thinking", False):
        return None
    existing_effort = existing_settings.get("openai_reasoning_effort")
    if existing_effort == "none":
        return None

    settings: OpenAIResponsesModelSettings = {}
    if existing_settings.get("openai_reasoning_summary") is None:
        settings["openai_reasoning_summary"] = _OPENAI_REASONING_SUMMARY
    if existing_effort is None and not profile.get(
        "thinking_enabled_by_default", False
    ):
        accepted_efforts = profile.get("openai_reasoning_efforts")
        effort: OpenAIReasoningEffort | None = (
            _DEFAULT_OPENAI_REASONING_EFFORT
            if accepted_efforts is None
            else next(
                (
                    effort
                    for effort in _OPENAI_REASONING_EFFORT_ORDER
                    if effort in accepted_efforts
                ),
                None,
            )
        )
        if effort is None:
            return None
        settings["openai_reasoning_effort"] = effort
    return settings or None


class _LiveFollowUps:
    def __init__(
        self,
        run_id: RunId,
        pending: ListPendingInstructions,
        acknowledge: AcknowledgeInstructionDelivery,
    ) -> None:
        self._run_id = run_id
        self._pending = pending
        self._acknowledge = acknowledge
        self._enqueued: dict[str, InstructionId] = {}

    async def _enqueue(self, ctx: RunContext) -> None:
        for instruction in await self._pending.execute(self._run_id):
            if instruction.id not in self._enqueued.values():
                enqueue_id = ctx.enqueue(instruction.prompt)
                if enqueue_id is not None:
                    self._enqueued[enqueue_id] = instruction.id

    def hooks(self) -> Hooks:
        return Hooks(
            before_model_request=self._before_request,
            after_model_request=self._after_request,
        )

    async def _before_request(
        self, ctx: RunContext, request: ModelRequestContext
    ) -> ModelRequestContext:
        await self._enqueue(ctx)
        return request

    async def _after_request(
        self,
        ctx: RunContext,
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        # A follow-up arriving during the final model call gets a turn too.
        await self._enqueue(ctx)
        return response

    async def delivered(self, enqueue_id: str) -> None:
        instruction_id = self._enqueued.get(enqueue_id)
        if instruction_id is not None:
            await self._acknowledge.execute(self._run_id, instruction_id)
            self._enqueued.pop(enqueue_id, None)


class PydanticCodingAgent(CodingAgent):
    def __init__(
        self,
        history: PydanticStepHistory,
        model: str | Model,
        tools: Callable[[RunId], FunctionToolset[object]],
        pending: ListPendingInstructions,
        acknowledge: AcknowledgeInstructionDelivery,
        record: Callable[
            [RunId, AgentText | ModelToolResponse | ModelUsage], Awaitable[None]
        ],
        *,
        submit_tool: SubmitToolExecution,
        list_tools: ListToolExecutions,
        wait_tools: WaitForToolExecutions,
        tasks: ToolTaskService,
    ) -> None:
        self._history = history
        self._model = model
        self._submit_tool = submit_tool
        self._list_tools = list_tools
        self._wait_tools = wait_tools
        self._tasks = tasks
        self._tools = tools
        self._pending = pending
        self._acknowledge = acknowledge
        self._record = record
        self._previews: dict[SessionId, StreamingResponsePreview] = {}

    def generation_preview(self, session_id: SessionId) -> GenerationPreview | None:
        preview = self._previews.get(session_id)
        return preview.read() if preview is not None else None

    async def infer(self, request: InferenceRequest) -> str:
        live = _LiveFollowUps(request.run_id, self._pending, self._acknowledge)

        async def observe(
            observation: AgentText | ModelToolResponse | ModelUsage,
        ) -> None:
            await self._record(request.run_id, observation)

        accepted: set[str] = set()
        proposed: dict[str, ToolCallPart] = {}

        async def stream_handler(
            _context: RunContext, events: AsyncIterable[AgentStreamEvent]
        ) -> None:
            preview = None
            if isinstance(events, AgentStream):
                events = cast(AgentStream[object, object], events)
                preview = StreamingResponsePreview(events)
                self._previews[request.session_id] = preview
            try:
                await observe_stream(
                    events,
                    observe,
                    preview=preview,
                    delivered=live.delivered,
                    accepted=accepted,
                    proposed=proposed,
                )
            finally:
                if preview is not None:
                    self._previews.pop(request.session_id, None)

        meter = RunMeter(observe)
        history, checkpoint = await self._history.resume(
            request.session_id, request.previous_runs, on_snapshot=meter.record_history
        )
        toolsets = [
            self._tools(request.run_id),
            execution_controls(request.run_id, self._list_tools, self._wait_tools),
        ]
        agent = Agent(
            self._model,
            instructions="Work in the isolated session VM.",
            model_settings=_openai_reasoning_settings(self._model),
            toolsets=toolsets,
            name="xi_coding",
            capabilities=[
                checkpoint,
                TimedToolExecution(
                    run_id=request.run_id,
                    submit=self._submit_tool,
                    tasks=self._tasks,
                    accepted=accepted,
                    tools="all",
                ),
                live.hooks(),
                meter.hooks(),
            ],
            defer_model_check=True,
            max_concurrency=1,
        )
        repositories = ", ".join(request.repositories)
        try:
            result = await agent.run(
                request.instruction,
                conversation_id=request.session_id.value,
                run_id=request.run_id.value,
                message_history=history,
                event_stream_handler=stream_handler,
                instructions=f"Session repositories: {repositories}.",
                usage=meter.usage,
                usage_limits=UsageLimits(
                    request_limit=None, tool_calls_limit=_TOOL_CALL_LIMIT
                ),
            )
            return result.output
        finally:
            await meter.persist()
