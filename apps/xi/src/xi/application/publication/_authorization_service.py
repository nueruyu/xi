from dataclasses import dataclass
from uuid import uuid4

from ...domain.publication import (
    ManageTargetProposal,
    PublicationProposal,
    PublicationScope,
    PublicationTarget,
    PushProposal,
)
from ...domain.repository_access import Decision, RepositoryRule
from ...domain.run import RunId
from ...domain.session import (
    ManagedBranch,
    ManagedPullRequest,
    ManagedTarget,
    Session,
    SessionId,
    SessionRepository,
)
from ._confirmation import (
    ApprovalDecision,
    PublicationConfirmation,
    PublicationConfirmationInbox,
)
from ._managed_target_service import ManagedTargetService


@dataclass(frozen=True, slots=True)
class PublicationApprovalState:
    pending: tuple[PublicationConfirmation, ...]
    grants: tuple[PublicationScope, ...]


class PublicationAuthorizationService:
    def __init__(
        self,
        confirmations: PublicationConfirmationInbox,
        sessions: SessionRepository | None = None,
        managed_targets: ManagedTargetService | None = None,
    ) -> None:
        self._sessions = sessions
        self._managed_targets = managed_targets
        self._confirmations = confirmations
        self._grants: dict[SessionId, set[PublicationScope]] = {}

    @staticmethod
    def _policy_decision(
        session: Session, proposal: PublicationProposal
    ) -> Decision | None:
        action = proposal.scope.action
        if action in ("manage_branch", "manage_pull_request"):
            return "deny"
        return session.repository_decision(
            proposal.target.repository,
            action,
            proposal.target.branch,
            number=proposal.target.number,
            creating_branch=isinstance(proposal, PushProposal) and proposal.creating,
        )

    async def _decision(
        self, session_id: SessionId, proposal: PublicationProposal
    ) -> Decision | None:
        if self._sessions is None:
            return None
        session = await self._sessions.get(session_id)
        if session is None or session.deleting:
            return "deny"
        return self._policy_decision(session, proposal)

    @staticmethod
    def _promotion_target(proposal: PublicationProposal) -> ManagedTarget | None:
        target = proposal.target
        if isinstance(proposal, PushProposal) and not proposal.creating:
            return ManagedBranch(target.repository, target.branch)
        if proposal.scope.action == "pull_request_update" and target.number is not None:
            return ManagedPullRequest(target.repository, target.number)
        return None

    async def _promote(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool:
        if self._sessions is None or self._managed_targets is None:
            return False
        target = self._promotion_target(proposal)
        if target is None:
            return False
        session = await self._sessions.get(session_id)
        if (
            session is None
            or session.deleting
            or session.manages(target)
            or target.repository
            not in {repo.slug for repo in session.environment.repositories}
        ):
            return False
        # Explicit deny is not an invitation to promote the target.
        rule: RepositoryRule = (
            "push.other_branches"
            if isinstance(target, ManagedBranch)
            else "pull_request.write.other"
        )
        for policy in (
            session.config.repositories,
            session.environment.config.repositories,
        ):
            configured = policy.decision(target.repository, rule)
            if configured == "deny":
                return False
            if configured is not None:
                break
        promoted = session.with_managed_target(target, managed=True)
        if self._policy_decision(promoted, proposal) == "deny":
            return False
        request = PublicationConfirmation(
            uuid4().hex,
            session_id,
            run_id,
            ManageTargetProposal(proposal.target),
            False,
        )
        if await self._confirmations.wait_for_decision(request) != "once":
            return False
        await self._managed_targets.set(session_id, target, managed=True)
        return True

    async def authorize(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool:
        decision = await self._decision(session_id, proposal)
        if decision == "deny" and await self._promote(session_id, run_id, proposal):
            decision = await self._decision(session_id, proposal)
        if decision in ("allow", "deny"):
            return decision == "allow"
        if decision is None and proposal.scope in self._grants.get(session_id, ()):
            return True
        request = PublicationConfirmation(
            uuid4().hex, session_id, run_id, proposal, decision is None
        )
        reply = await self._confirmations.wait_for_decision(request)
        return reply != "deny" and await self._decision(session_id, proposal) != "deny"

    def revoke_target(self, session_id: SessionId, target: ManagedTarget) -> None:
        publication_target = (
            PublicationTarget(target.repository, target.branch)
            if isinstance(target, ManagedBranch)
            else PublicationTarget(target.repository, number=target.number)
        )
        for scope in tuple(self._grants.get(session_id, ())):
            if scope.target == publication_target:
                self.revoke(session_id, scope)

    def has_pending(self, session_id: SessionId) -> bool:
        return bool(self._confirmations.pending(session_id))

    def state(self, session_id: SessionId) -> PublicationApprovalState:
        grants = tuple(
            sorted(
                self._grants.get(session_id, ()),
                key=lambda scope: (
                    scope.target.repository,
                    scope.target.branch,
                    scope.target.number or 0,
                    scope.target.comment_id or "",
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
