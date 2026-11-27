from ....domain.session import RunRepository, SessionId, SessionRepository
from ... import TransactionScope
from .._load import load_session
from .._ports import CodingAgent, SessionWorkspaces


class DeleteSession:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        workspaces: SessionWorkspaces,
        agent: CodingAgent,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._workspaces = workspaces
        self._agent = agent
        self._transaction_scope = transaction_scope

    async def execute(self, session_id: str) -> None:
        async with self._transaction_scope():
            current = await load_session(self._sessions, SessionId(session_id))
            session = current.begin_deletion(
                has_queued_runs=await self._runs.has_queued(current.id)
            )
            await self._sessions.save(session)

        await self._workspaces.delete(session)
        await self._agent.delete_history(session.id)

        async with self._transaction_scope():
            await self._sessions.delete(session.id)
