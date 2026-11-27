from datetime import UTC, datetime
from uuid import uuid4

from ....domain.session import (
    Instruction,
    InstructionId,
    RunId,
    RunRepository,
    SessionId,
)
from ... import TransactionScope
from .._activity import RunEvent
from .._activity_log import RunActivityLog
from .._dto import SendFollowUpRequest
from .._load import load_run


class SendFollowUp:
    def __init__(
        self,
        runs: RunRepository,
        activity: RunActivityLog,
        transaction_scope: TransactionScope,
    ) -> None:
        self._runs = runs
        self._activity = activity
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, run_id: str, request: SendFollowUpRequest
    ) -> None:
        instruction = Instruction(
            InstructionId(uuid4().hex), request.prompt, datetime.now(UTC).isoformat()
        )
        async with self._transaction_scope():
            current = await load_run(
                self._runs, RunId(run_id), session_id=SessionId(session_id)
            )
            await self._runs.save(current.accept_instruction(instruction))
            await self._activity.append(
                RunEvent(
                    current.id,
                    "follow_up_accepted",
                    instruction.prompt,
                    detail=instruction.id.value,
                )
            )
