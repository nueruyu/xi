import json
from collections.abc import AsyncIterable, Awaitable, Callable

from pydantic_ai.messages import (
    AgentStreamEvent,
    EnqueuedMessagesEvent,
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartEndEvent,
    TextPart,
)

from ...application.run import ObservationKind, RecordObservation, RunObservation
from ...domain.run import RunId


class ActivityReporter:
    def __init__(self, run_id: RunId, record: RecordObservation) -> None:
        self._run_id = run_id
        self._record = record

    async def write(
        self,
        kind: ObservationKind,
        text: str,
        *,
        detail: str | None = None,
        repo: str | None = None,
    ) -> None:
        await self._record(RunObservation(self._run_id, kind, text, detail, repo))

    async def record_stream(
        self,
        events: AsyncIterable[AgentStreamEvent],
        *,
        delivered: Callable[[str], Awaitable[None]] | None,
    ) -> None:
        async for event in events:
            if isinstance(event, EnqueuedMessagesEvent):
                if delivered is not None:
                    await delivered(event.enqueue_id)
            elif isinstance(event, FunctionToolCallEvent):
                detail = json.dumps(event.part.args, ensure_ascii=False, default=str)
                await self.write("tool_call", event.part.tool_name, detail=detail)
            elif isinstance(event, FunctionToolResultEvent):
                detail = str(event.part.content)
                await self.write(
                    "tool_result", event.part.tool_name, detail=detail[:120_000]
                )
            elif isinstance(event, PartEndEvent) and isinstance(event.part, TextPart):
                if event.part.content.strip():
                    await self.write("text", event.part.content)
