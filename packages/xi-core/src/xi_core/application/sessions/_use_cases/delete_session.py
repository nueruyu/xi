from ....domain.run import RunRepository
from ....domain.session import SessionId, SessionRepository
from ... import TransactionScope
from ...exceptions import NotFoundError
from ...run import PublicationApprovals
from .._ports import ModelHistoryRemoval, WorkspaceRemoval


class DeleteSession:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        workspaces: WorkspaceRemoval,
        history: ModelHistoryRemoval,
        approvals: PublicationApprovals,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._workspaces = workspaces
        self._history = history
        self._approvals = approvals
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str) -> None:
        async with self._transaction_scope():
            current = await self._sessions.get(SessionId(session_id))
            if current is None:
                raise NotFoundError("Session not found.")
            session = current.begin_deletion(
                has_queued_runs=await self._runs.has_queued(current.id)
            )
            await self._sessions.save(session)

        await self._workspaces.delete(session.id)
        await self._history.delete(session.id)
        self._approvals.clear_session(session.id)

        async with self._transaction_scope():
            await self._sessions.delete(session.id)
