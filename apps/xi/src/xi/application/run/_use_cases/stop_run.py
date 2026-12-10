from ....domain.run import RunId, RunRepository
from ....domain.session import SessionId, SessionRepository
from ....domain.session_job import RunExecution
from ... import HistoryRecorder, TransactionScope
from ...exceptions import NotFoundError
from ...session_job import SessionJobQueue
from .._history import record_status
from .._session_activity import record_run_activity


class StopRun:
    def __init__(
        self,
        runs: RunRepository,
        transaction_scope: TransactionScope,
        queue: SessionJobQueue,
        sessions: SessionRepository,
        history: HistoryRecorder,
    ) -> None:
        self._runs = runs
        self._history = history
        self._sessions = sessions
        self._transaction_scope = transaction_scope
        self._queue = queue

    async def execute(self, session_id: str, run_id: str) -> None:
        async with self._transaction_scope():
            current = await self._runs.get_in_session(
                SessionId(session_id), RunId(run_id)
            )
            if current is None:
                raise NotFoundError("Run not found in this session.")
            stopped = current.request_stop()
            if stopped is not current:
                await self._runs.save(stopped)
                await record_status(self._history, stopped)
                await record_run_activity(self._sessions, current.id)
            await self._queue.cancel(current.session_id, RunExecution(current.id))
