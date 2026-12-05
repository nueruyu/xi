from ....domain.run import RunId, RunRepository
from .._raw_history import HistoryPage, validate_history_limit
from .._run_history_query_service import RunHistoryQueryService


class ReadRunHistory:
    def __init__(self, runs: RunRepository, queries: RunHistoryQueryService) -> None:
        self._runs = runs
        self._queries = queries

    async def execute(
        self, current_run: RunId, run_id: str, cursor: str | None, limit: int
    ) -> HistoryPage:
        validate_history_limit(limit)
        run = await self._runs.get(current_run)
        if run is None:
            raise ValueError("Run not found.")
        target = RunId(run_id)
        if await self._runs.get_in_session(run.session_id, target) is None:
            raise ValueError("Run not found in this session.")
        return await self._queries.read(run.session_id, target, cursor, limit)
