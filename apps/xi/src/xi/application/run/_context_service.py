from agent_context import Context, ContextBudget, ContextBuilder, ContextEntry

from ...domain.run import Run
from ...domain.session import SessionId
from ..history import RunHistoryQueryService, history_record_text
from ._query_service import RunQueryService
from ._view import RunContextSource

_RAW_FALLBACK_TOKENS = 4096
_INSTRUCTION_PREVIEW_CHARS = 240
_PARTIAL_HISTORY = "Partial original history; retrieve remaining records by Run ID."


class ContextService:
    def __init__(
        self,
        runs: RunQueryService,
        history: RunHistoryQueryService,
        builder: ContextBuilder,
        budget: ContextBudget,
    ) -> None:
        self._runs = runs
        self._history = history
        self._builder = builder
        self._budget = budget

    async def build(self, run: Run) -> Context:
        instruction = run.initial_instruction.prompt
        self._budget.require(instruction)
        entries: list[ContextEntry] = []
        sources = await self._runs.previous_context(run.session_id, run.id)
        for priority, source in enumerate(sources):
            representations = await self._representations(run.session_id, source)
            entries.append(
                ContextEntry(source.run_id.value, representations, priority=priority)
            )
        return self._builder.build(entries, self._budget, instruction=instruction)

    async def _representations(
        self, session_id: SessionId, source: RunContextSource
    ) -> tuple[str, ...]:
        header = f"Run status: {source.status}"
        if source.summary is not None:
            title = f"{header}\n{source.summary.title}"
            return (f"{title}\n{source.summary.content}", title, "")
        return await self._raw_representations(session_id, source, header)

    async def _raw_representations(
        self, session_id: SessionId, source: RunContextSource, header: str
    ) -> tuple[str, ...]:
        label = f"{header}\nOriginal recorded history (summary unavailable):"
        preview = label
        parts = [label]
        limit = min(_RAW_FALLBACK_TOKENS, self._budget.available_tokens)
        size = self._budget.estimate(label + "\n" + _PARTIAL_HISTORY)
        async for entry in self._history.records(session_id, source.run_id):
            if (
                entry.kind == "instruction"
                and entry.field == "text"
                and entry.offset == 0
            ):
                text = entry.text[:_INSTRUCTION_PREVIEW_CHARS]
                if len(text.encode("utf-8")) < entry.total_bytes:
                    text += "..."
                preview = f"{label}\nInitial instruction: {text}"
            part = history_record_text(entry)
            size += self._budget.estimate("\n" + part)
            if size > limit:
                if len(parts) == 1:
                    return (preview, "")
                parts.append(_PARTIAL_HISTORY)
                break
            parts.append(part)
        detail = "\n".join(parts)
        return (detail, preview, "")
