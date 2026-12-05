from ....domain.run import RunId, RunRepository
from .._raw_history import (
    MAX_HISTORY_QUERY_BYTES,
    HistoryPage,
    validate_history_limit,
)
from .._run_history_query_service import RunHistoryQueryService


class SearchHistory:
    def __init__(self, runs: RunRepository, queries: RunHistoryQueryService) -> None:
        self._runs = runs
        self._queries = queries

    async def execute(
        self,
        current_run: RunId,
        query: str,
        run_id: str | None,
        tool: str | None,
        kind: str | None,
        cursor: str | None,
        limit: int,
    ) -> HistoryPage:
        validate_history_limit(limit)
        if not 0 < len(query.encode("utf-8")) <= MAX_HISTORY_QUERY_BYTES:
            raise ValueError(
                f"History query must contain 1 to {MAX_HISTORY_QUERY_BYTES} UTF-8 bytes."
            )
        run = await self._runs.get(current_run)
        if run is None:
            raise ValueError("Run not found.")
        target = RunId(run_id) if run_id is not None else None
        if (
            target is not None
            and await self._runs.get_in_session(run.session_id, target) is None
        ):
            raise ValueError("Run not found in this session.")
        return await self._queries.search(
            run.session_id, query, target, tool, kind, cursor, limit
        )
