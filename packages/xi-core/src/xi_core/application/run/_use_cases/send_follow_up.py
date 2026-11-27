from datetime import UTC, datetime
from uuid import uuid4

from ....domain.run import (
    Instruction,
    InstructionId,
    RunId,
    RunRepository,
)
from ....domain.session import SessionId
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import SendFollowUpRequest


class SendFollowUp:
    def __init__(
        self,
        runs: RunRepository,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, run_id: str, request: SendFollowUpRequest
    ) -> None:
        instruction = Instruction(
            InstructionId(uuid4().hex), request.prompt, datetime.now(UTC).isoformat()
        )
        async with self._transaction_scope():
            current = await self._runs.get_in_session(
                SessionId(session_id), RunId(run_id)
            )
            if current is None:
                raise NotFoundError("Run not found in this session.")
            await self._runs.save(current.accept_instruction(instruction))
