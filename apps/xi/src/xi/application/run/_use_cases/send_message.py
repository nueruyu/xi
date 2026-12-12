from datetime import UTC, datetime
from uuid import uuid4

from ....domain.exceptions import ConflictError
from ....domain.run import (
    Instruction,
    InstructionId,
    Run,
    RunId,
    RunRepository,
)
from ....domain.session import SessionId, SessionRepository, SessionSummaryRepository
from ... import HistoryRecorder, TransactionScope
from ...exceptions import NotFoundError
from ...session_job import SessionJobQueue, enqueue_run_execution
from .._dto import SendMessageRequest, SendMessageResponse, run_dto
from .._history import record_status
from .._instruction_submission import InstructionSubmissions, SubmittedInstruction
from .._view import run_view


class SendMessage:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        submissions: InstructionSubmissions,
        transaction_scope: TransactionScope,
        queue: SessionJobQueue,
        history: HistoryRecorder,
        summaries: SessionSummaryRepository,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._history = history
        self._submissions = submissions
        self._transaction_scope = transaction_scope
        self._queue = queue
        self._summaries = summaries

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
            if request.submission_id is not None:
                prior = await self._submissions.find(session.id, request.submission_id)
                if prior is not None:
                    prior_run = await self._runs.get_in_session(
                        session.id, prior.run_id
                    )
                    if (
                        prior_run is None
                        or prior_run.initial_instruction.id != prior.instruction_id
                        or prior_run.initial_instruction.prompt != instruction.prompt
                        or prior_run.model_profile != request.model_profile
                    ):
                        raise ConflictError(
                            "This submission was already used for a different instruction."
                        )
                    if prior_run.status == "queued":
                        await self._enqueue(prior_run)
                    return SendMessageResponse(run=run_dto(run_view(prior_run)))
            session.require_open()
            run = Run.queue(
                RunId(uuid4().hex),
                session.id,
                instruction,
                model_profile=request.model_profile,
            )
            await self._runs.add(run)
            await record_status(self._history, run)
            await self._sessions.save(session.record_activity())
            if request.submission_id is not None:
                await self._submissions.record(
                    session.id,
                    request.submission_id,
                    SubmittedInstruction(run.id, instruction.id),
                )
            await self._enqueue(run)
        return SendMessageResponse(run=run_dto(run_view(run)))

    async def _enqueue(self, run: Run) -> None:
        await enqueue_run_execution(run, self._runs, self._summaries, self._queue)
