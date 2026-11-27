from ....domain.run import RunId, RunRepository
from ....domain.session import SessionId
from ... import TransactionScope
from ...exceptions import NotFoundError


class CancelQueuedRun:
    def __init__(
        self, runs: RunRepository, transaction_scope: TransactionScope
    ) -> None:
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str, run_id: str) -> None:
        async with self._transaction_scope():
            run = await self._runs.get_in_session(SessionId(session_id), RunId(run_id))
            if run is None:
                raise NotFoundError("Run not found in this session.")
            cancelled = run.cancel_queued()
            if cancelled is not run:
                await self._runs.save(cancelled)
