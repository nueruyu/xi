from collections.abc import Awaitable, Callable

from ....domain.run import RunRepository
from ....domain.session import SessionId, SessionRepository
from ... import TransactionScope
from ...exceptions import NotFoundError


class DeleteSession:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        delete_workspace: Callable[[SessionId], Awaitable[None]],
        delete_model_history: Callable[[SessionId], Awaitable[None]],
        forget_publication_grants: Callable[[SessionId], None],
        transaction_scope: TransactionScope,
        *,
        delete_tool_output: Callable[[SessionId], Awaitable[None]] | None = None,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._delete_workspace = delete_workspace
        self._delete_model_history = delete_model_history
        self._forget_publication_grants = forget_publication_grants
        self._transaction_scope = transaction_scope
        self._delete_tool_output = delete_tool_output

    async def execute(self, session_id: str) -> None:
        async with self._transaction_scope():
            current = await self._sessions.get(SessionId(session_id))
            if current is None:
                raise NotFoundError("Session not found.")
            session = current.begin_deletion(
                has_queued_runs=await self._runs.has_queued(current.id)
            )
            await self._sessions.save(session)

        await self._delete_workspace(session.id)
        await self._delete_model_history(session.id)
        if self._delete_tool_output is not None:
            await self._delete_tool_output(session.id)
        self._forget_publication_grants(session.id)

        async with self._transaction_scope():
            await self._sessions.delete(session.id)
