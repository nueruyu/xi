from agent_context import Context, ContextBudget, ContextBuilder, ContextEntry

from ...domain.run import Run
from ..history import RunHistoryQueryService, history_record_text
from ._query_service import RunQueryService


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
        entries: list[ContextEntry] = []
        instruction = run.initial_instruction.prompt
        for source in await self._runs.previous_context(run.session_id, run.id):
            header = f"Run status: {source.status}\n"
            if source.summary is not None:
                content = header + source.summary.title + "\n" + source.summary.content
            else:
                parts = [header, "Original recorded history (summary unavailable):"]
                estimated = len("\n".join(parts).encode("utf-8"))
                async for entry in self._history.records(run.session_id, source.run_id):
                    part = history_record_text(entry)
                    estimated += len(part.encode("utf-8")) + 1
                    self._budget.require_bytes(estimated)
                    parts.append(part)
                content = "\n".join(parts)
            entries.append(ContextEntry(source.run_id.value, content))
            self._builder.build(entries, self._budget, instruction=instruction)
        return self._builder.build(entries, self._budget, instruction=instruction)
