import asyncio
from dataclasses import dataclass

from ...application.publication import (
    ApprovalDecision,
    PublicationConfirmation,
    PublicationConfirmationInbox,
)
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class _Waiting:
    request: PublicationConfirmation
    response: asyncio.Future[ApprovalDecision]


class InMemoryPublicationConfirmationInbox(PublicationConfirmationInbox):
    def __init__(self) -> None:
        self._waiting: dict[str, _Waiting] = {}

    async def wait_for_decision(
        self, request: PublicationConfirmation
    ) -> ApprovalDecision:
        waiting = _Waiting(request, asyncio.get_running_loop().create_future())
        self._waiting[request.id] = waiting
        try:
            return await waiting.response
        finally:
            self._waiting.pop(request.id, None)

    def pending(self, session_id: SessionId) -> tuple[PublicationConfirmation, ...]:
        return tuple(
            item.request
            for item in self._waiting.values()
            if item.request.session_id == session_id and not item.response.done()
        )

    def respond(
        self, session_id: SessionId, request_id: str, decision: ApprovalDecision
    ) -> PublicationConfirmation | None:
        waiting = self._waiting.get(request_id)
        if (
            waiting is None
            or waiting.request.session_id != session_id
            or waiting.response.done()
        ):
            return None
        if decision == "session" and not waiting.request.can_grant:
            raise ValueError("This policy requires a decision for each operation.")
        waiting.response.set_result(decision)
        return waiting.request
