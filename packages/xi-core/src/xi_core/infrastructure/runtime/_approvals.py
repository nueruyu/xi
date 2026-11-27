import asyncio
from dataclasses import dataclass
from uuid import uuid4

from ...application.run import (
    ApprovalDecision,
    PendingPublication,
    PublicationApprovals,
    PublicationApprovalState,
)
from ...domain.run import PublicationProposal, PublicationScope, RunId
from ...domain.session import SessionId


@dataclass(frozen=True, slots=True)
class _Waiting:
    session_id: SessionId
    request: PendingPublication
    decision: asyncio.Future[ApprovalDecision]


class InMemoryPublicationApprovals(PublicationApprovals):
    def __init__(self) -> None:
        self._waiting: dict[str, _Waiting] = {}
        self._grants: dict[SessionId, set[PublicationScope]] = {}

    async def request(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool:
        if proposal.scope in self._grants.get(session_id, ()):
            return True
        request_id = uuid4().hex
        waiting = _Waiting(
            session_id,
            PendingPublication(request_id, run_id, proposal),
            asyncio.get_running_loop().create_future(),
        )
        self._waiting[request_id] = waiting
        try:
            decision = await waiting.decision
            return decision != "deny"
        finally:
            self._waiting.pop(request_id, None)

    def state(self, session_id: SessionId) -> PublicationApprovalState:
        pending = tuple(
            item.request
            for item in self._waiting.values()
            if item.session_id == session_id and not item.decision.done()
        )
        grants = tuple(
            sorted(
                self._grants.get(session_id, ()),
                key=lambda item: (item.repository, item.branch, item.action),
            )
        )
        return PublicationApprovalState(pending, grants)

    def decide(
        self, session_id: SessionId, approval_id: str, decision: ApprovalDecision
    ) -> bool:
        item = self._waiting.get(approval_id)
        if item is None or item.session_id != session_id or item.decision.done():
            return False
        if decision == "session":
            self._grants.setdefault(session_id, set()).add(item.request.proposal.scope)
        item.decision.set_result(decision)
        return True

    def revoke(self, session_id: SessionId, scope: PublicationScope) -> None:
        grants = self._grants.get(session_id)
        if grants is not None:
            grants.discard(scope)
            if not grants:
                self._grants.pop(session_id)

    def clear_session(self, session_id: SessionId) -> None:
        self._grants.pop(session_id, None)
        for item in self._waiting.values():
            if item.session_id == session_id and not item.decision.done():
                item.decision.cancel()
