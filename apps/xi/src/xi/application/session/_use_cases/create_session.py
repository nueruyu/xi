from datetime import UTC, datetime
from uuid import uuid4

from ....domain.environment import EnvironmentId, EnvironmentRepository
from ....domain.session import Session, SessionId, SessionRepository
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import CreateSessionRequest, CreateSessionResponse
from .._mapping import session_dto, session_view


class CreateSession:
    def __init__(
        self,
        environments: EnvironmentRepository,
        sessions: SessionRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._environments = environments
        self._sessions = sessions
        self._transaction_scope = transaction_scope

    async def execute(self, request: CreateSessionRequest) -> CreateSessionResponse:
        async with self._transaction_scope():
            environment = await self._environments.get(
                EnvironmentId(request.environment_id)
            )
            if environment is None:
                raise NotFoundError("Environment not found.")
            session = Session(
                SessionId(uuid4().hex),
                environment.id,
                environment.spec,
                request.title.strip() or "New session",
                datetime.now(UTC).isoformat(),
            )
            await self._sessions.add(session)
        return CreateSessionResponse(session=session_dto(session_view(session)))
