import agent_context
from agent_context.exceptions import ContextBudgetError

from ...application.history import RunHistoryQueryService, history_record_text
from ...application.run import (
    Context,
    ContextService,
    RunContextSource,
    RunQueryService,
    SelectedContextEntry,
)
from ...domain.run import RunId
from ...domain.session import SessionId

_RAW_FALLBACK_TOKENS = 4096
_INSTRUCTION_PREVIEW_CHARS = 240
_PARTIAL_HISTORY = "Partial original history; retrieve remaining records by Run ID."


class AgentContextService(ContextService):
    def __init__(
        self,
        runs: RunQueryService,
        history: RunHistoryQueryService,
        budget: agent_context.ContextBudget,
    ) -> None:
        self._runs = runs
        self._history = history
        self._builder = agent_context.ContextBuilder()
        self._budget = budget

    async def build(
        self, session_id: SessionId, run_id: RunId, *, instruction: str
    ) -> Context:
        try:
            self._budget.require(instruction)
            entries: list[agent_context.ContextEntry] = []
            sources = await self._runs.previous_context(session_id, run_id)
            for priority, source in enumerate(sources):
                representations = await self._representations(session_id, source)
                entries.append(
                    agent_context.ContextEntry(
                        source.run_id.value, representations, priority=priority
                    )
                )
            selected = self._builder.build(
                entries, self._budget, instruction=instruction
            )
        except ContextBudgetError as error:
            raise ValueError(str(error)) from error
        return Context(
            tuple(
                SelectedContextEntry(entry.reference, entry.content, entry.level)
                for entry in selected.entries
            ),
            selected.omitted_count,
        )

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


def render_context(context: Context) -> str:
    return agent_context.Context(
        tuple(
            agent_context.SelectedContextEntry(
                entry.reference, entry.content, entry.level
            )
            for entry in context.entries
        ),
        context.omitted_count,
    ).text
