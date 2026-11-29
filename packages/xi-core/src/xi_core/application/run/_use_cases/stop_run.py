from ....domain.run import RunId, RunRepository
from ....domain.session import SessionId
from ... import TransactionScope
from ...exceptions import NotFoundError


class StopRun:
    def __init__(
        self, runs: RunRepository, transaction_scope: TransactionScope
    ) -> None:
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str, run_id: str) -> None:
        async with self._transaction_scope():
            current = await self._runs.get_in_session(
                SessionId(session_id), RunId(run_id)
            )
            if current is None:
                raise NotFoundError("Run not found in this session.")
            stopped = current.request_stop()
            if stopped is not current:
                await self._runs.save(stopped, previous=current)
