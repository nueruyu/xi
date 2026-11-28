from dataclasses import dataclass
from uuid import uuid4

from ...domain.publication import PublicationProposal, PublicationScope
from ...domain.repository_access import Decision
from ...domain.run import RunId
from ...domain.session import SessionId, SessionRepository
from ._confirmation import (
    ApprovalDecision,
    PublicationConfirmation,
    PublicationConfirmationInbox,
)


@dataclass(frozen=True, slots=True)
class PublicationApprovalState:
    pending: tuple[PublicationConfirmation, ...]
    grants: tuple[PublicationScope, ...]


class PublicationAuthorizationService:
    def __init__(
        self,
        confirmations: PublicationConfirmationInbox,
        sessions: SessionRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._confirmations = confirmations
        self._grants: dict[SessionId, set[PublicationScope]] = {}

    async def _decision(
        self, session_id: SessionId, scope: PublicationScope
    ) -> Decision | None:
        if self._sessions is None:
            return None
        session = await self._sessions.get(session_id)
        if session is None or session.deleting:
            return "deny"
        return session.repository_decision(
            scope.target.repository, scope.action, scope.target.branch
        )

    async def authorize(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool:
        decision = await self._decision(session_id, proposal.scope)
        if decision in ("allow", "deny"):
            return decision == "allow"
        if decision is None and proposal.scope in self._grants.get(session_id, ()):
            return True
        request = PublicationConfirmation(
            uuid4().hex, session_id, run_id, proposal, decision is None
        )
        reply = await self._confirmations.wait_for_decision(request)
        return (
            reply != "deny"
            and await self._decision(session_id, proposal.scope) != "deny"
        )

    def has_pending(self, session_id: SessionId) -> bool:
        return bool(self._confirmations.pending(session_id))

    def state(self, session_id: SessionId) -> PublicationApprovalState:
        grants = tuple(
            sorted(
                self._grants.get(session_id, ()),
                key=lambda scope: (
                    scope.target.repository,
                    scope.target.branch,
                    scope.action,
                ),
            )
        )
        return PublicationApprovalState(self._confirmations.pending(session_id), grants)

    def decide(
        self, session_id: SessionId, approval_id: str, decision: ApprovalDecision
    ) -> bool:
        request = self._confirmations.respond(session_id, approval_id, decision)
        if request is None:
            return False
        if decision == "session" and request.can_grant:
            self._grants.setdefault(session_id, set()).add(request.proposal.scope)
        return True

    def revoke(self, session_id: SessionId, scope: PublicationScope) -> None:
        grants = self._grants.get(session_id)
        if grants is not None:
            grants.discard(scope)
            if not grants:
                self._grants.pop(session_id)

    def forget_session_grants(self, session_id: SessionId) -> None:
        self._grants.pop(session_id, None)
