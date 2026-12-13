from dataclasses import dataclass
from uuid import uuid4

from ...domain.publication import (
    BranchTarget,
    ManageTargetProposal,
    PublicationProposal,
    PublicationScope,
    PullRequestTarget,
    PushProposal,
)
from ...domain.repository_access import RepositoryPermission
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
    ) -> RepositoryPermission:
        action = proposal.scope.action
        if action in ("manage_branch", "manage_pull_request"):
            return RepositoryPermission("deny", True)
        return session.repository_permission(
            proposal.target.repository,
            action,
            proposal.target.branch if isinstance(proposal.target, BranchTarget) else "",
            number=proposal.target.number
            if isinstance(proposal.target, PullRequestTarget)
            else None,
            creating_branch=isinstance(proposal, PushProposal) and proposal.creating,
        )

    async def _decision(
        self, session_id: SessionId, proposal: PublicationProposal
    ) -> RepositoryPermission:
        if self._sessions is None:
            return RepositoryPermission(None, False)
        session = await self._sessions.get(session_id)
        if session is None or session.deleting:
            return RepositoryPermission("deny", True)
        return self._policy_decision(session, proposal)

    @staticmethod
    def _promotion_target(proposal: PublicationProposal) -> ManagedTarget | None:
        target = proposal.target
        if isinstance(proposal, PushProposal) and not proposal.creating:
            return ManagedBranch(target.repository, target.branch)
        if proposal.scope.action == "pull_request_update" and isinstance(
            target, PullRequestTarget
        ):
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
        if not self._policy_decision(session, proposal).may_promote:
            return False
        promoted = session.with_managed_target(target, managed=True)
        if self._policy_decision(promoted, proposal).decision == "deny":
            return False
        publication_target = (
            BranchTarget(target.repository, target.branch)
            if isinstance(target, ManagedBranch)
            else PullRequestTarget(target.repository, target.number)
        )
        request = PublicationConfirmation(
            uuid4().hex,
            session_id,
            run_id,
            ManageTargetProposal(publication_target),
            False,
        )
        if await self._confirmations.wait_for_decision(request) != "once":
            return False
        # Recheck policy changes while the user was reviewing the request.
        session = await self._sessions.get(session_id)
        if session is None or session.deleting:
            return False
        if session.manages(target):
            return True
        if not self._policy_decision(session, proposal).may_promote:
            return False
        if self._policy_decision(
            session.with_managed_target(target, managed=True), proposal
        ).decision == "deny":
            return False
        await self._managed_targets.set(session_id, target, managed=True)
        return True

    async def authorize(
        self, session_id: SessionId, run_id: RunId, proposal: PublicationProposal
    ) -> bool:
        permission = await self._decision(session_id, proposal)
        if permission.may_promote and await self._promote(session_id, run_id, proposal):
            permission = await self._decision(session_id, proposal)
        decision = permission.decision
        if decision in ("allow", "deny"):
            return decision == "allow"
        if decision is None and proposal.scope in self._grants.get(session_id, ()):
            return True
        request = PublicationConfirmation(
            uuid4().hex, session_id, run_id, proposal, decision is None
        )
        reply = await self._confirmations.wait_for_decision(request)
        current = await self._decision(session_id, proposal)
        return reply != "deny" and current.decision != "deny"

    def revoke_target(self, session_id: SessionId, target: ManagedTarget) -> None:
        publication_target = (
            BranchTarget(target.repository, target.branch)
            if isinstance(target, ManagedBranch)
            else PullRequestTarget(target.repository, target.number)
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
                    scope.action,
                    repr(scope.target),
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
