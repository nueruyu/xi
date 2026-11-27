from datetime import UTC, datetime
from uuid import uuid4

from ....domain.session import (
    Instruction,
    InstructionId,
    Publication,
    Run,
    RunId,
    RunRepository,
    SessionId,
    SessionRepository,
)
from ... import TransactionScope
from .._activity import RunEvent
from .._activity_log import RunActivityLog
from .._dto import SendMessageRequest, SendMessageResponse
from .._load import load_session
from .._mapping import run_dto


def _publication(request: SendMessageRequest) -> Publication:
    if "publication" in request.model_fields_set:
        return request.publication
    # Natural-language authority is deliberately limited to an explicit whole request.
    action = "".join(request.prompt.strip().lower().rstrip(".!\u3002\uff01").split())
    if action in {
        "pr\u4f5c\u6210",
        "pr\u307e\u3067\u4f5c\u3063\u3066",
        "pr\u3092\u4f5c\u6210\u3057\u3066",
        "openapullrequest",
        "createapr",
    }:
        return "pull_request"
    if action in {
        "push",
        "push\u3057\u3066",
        "\u30b3\u30df\u30c3\u30c8\u3057\u3066push\u3057\u3066",
        "commitandpush",
    }:
        return "push"
    return "none"


class SendMessage:
    def __init__(
        self,
        sessions: SessionRepository,
        runs: RunRepository,
        activity: RunActivityLog,
        transaction_scope: TransactionScope,
    ) -> None:
        self._sessions = sessions
        self._runs = runs
        self._activity = activity
        self._transaction_scope = transaction_scope

    async def execute(
        self, session_id: str, request: SendMessageRequest
    ) -> SendMessageResponse:
        instruction = Instruction(
            InstructionId(uuid4().hex), request.prompt, datetime.now(UTC).isoformat()
        )
        async with self._transaction_scope():
            session = await load_session(self._sessions, SessionId(session_id))
            session.require_open()
            run = Run.queue(
                RunId(uuid4().hex), session.id, instruction, _publication(request)
            )
            await self._runs.add(run)
            await self._activity.append(
                RunEvent(run.id, "queued", "Instruction queued.")
            )
        return SendMessageResponse(run=run_dto(run))
