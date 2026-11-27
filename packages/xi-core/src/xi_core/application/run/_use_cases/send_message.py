from datetime import UTC, datetime
from uuid import uuid4

from ....domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunRepository,
)
from ....domain.session import SessionId, SessionRepository
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import SendMessageRequest, SendMessageResponse, run_dto
from .._view import run_view


class SendMessage:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, request: SendMessageRequest
    ) -> SendMessageResponse:
        instruction = Instruction(
            InstructionId(uuid4().hex), request.prompt, datetime.now(UTC).isoformat()
        )
        async with self._transaction_scope():
            session = await self._sessions.get(SessionId(session_id))
            if session is None:
                raise NotFoundError("Session not found.")
            session.require_open()
            run = Run.queue(RunId(uuid4().hex), session.id, instruction)
            await self._runs.add(run)
        return SendMessageResponse(run=run_dto(run_view(run)))
