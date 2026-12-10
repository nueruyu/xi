from datetime import UTC, datetime
from uuid import uuid4

from ....domain.exceptions import ConflictError
from ....domain.run import (
    Instruction,
    InstructionId,
    RunId,
    RunRepository,
)
from ....domain.session import SessionId, SessionRepository
from ... import HistoryRecorder, TransactionScope
from ...exceptions import NotFoundError
from .._dto import SendFollowUpRequest
from .._history import record_follow_up
from .._instruction_submission import InstructionSubmissions, SubmittedInstruction
from .._session_activity import record_run_activity


class SendFollowUp:
    def __init__(
        self,
        runs: RunRepository,
        submissions: InstructionSubmissions,
        transaction_scope: TransactionScope,
        sessions: SessionRepository,
        history: HistoryRecorder,
    ) -> None:
        self._runs = runs
        self._history = history
        self._sessions = sessions
        self._submissions = submissions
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
            if request.submission_id is not None:
                prior = await self._submissions.find(
                    current.session_id, request.submission_id
                )
                if prior is not None:
                    matches = prior.run_id == current.id and any(
                        item.instruction.id == prior.instruction_id
                        and item.instruction.prompt == instruction.prompt
                        for item in current.live_inputs
                    )
                    if not matches:
                        raise ConflictError(
                            "This submission was already used for a different instruction."
                        )
                    return
            await self._runs.save(current.accept_instruction(instruction))
            await record_follow_up(
                self._history, current.id, instruction.id, delivered=False
            )
            await record_run_activity(self._sessions, current.id)
            if request.submission_id is not None:
                await self._submissions.record(
                    current.session_id,
                    request.submission_id,
                    SubmittedInstruction(current.id, instruction.id),
                )
