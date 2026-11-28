from pydantic import BaseModel, ConfigDict

from ...domain.publication import (
    PublicationAction,
    PublicationScope,
    PublicationTarget,
    PullRequestProposal,
)
from ._authorization_service import PublicationApprovalState
from ._confirmation import ApprovalDecision


class PublicationScopeDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: PublicationAction
    repository: str
    branch: str

    def scope(self) -> PublicationScope:
        return PublicationScope(
            self.action, PublicationTarget(self.repository, self.branch)
        )


class PublicationProposalDTO(PublicationScopeDTO):
    can_grant: bool = True
    id: str
    run_id: str
    commit: str
    title: str | None
    body: str | None
    base_branch: str | None


class PublicationApprovalsDTO(BaseModel):
    pending: list[PublicationProposalDTO]
    grants: list[PublicationScopeDTO]


class PublicationDiffDTO(BaseModel):
    base_commit: str
    commit: str
    patch: str


class DecidePublicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ApprovalDecision


def approvals_dto(state: PublicationApprovalState) -> PublicationApprovalsDTO:
    return PublicationApprovalsDTO(
        pending=[
            PublicationProposalDTO(
                id=item.id,
                can_grant=item.can_grant,
                run_id=item.run_id.value,
                action=item.proposal.scope.action,
                repository=item.proposal.target.repository,
                branch=item.proposal.target.branch,
                commit=item.proposal.commit,
                title=item.proposal.title
                if isinstance(item.proposal, PullRequestProposal)
                else None,
                body=item.proposal.body
                if isinstance(item.proposal, PullRequestProposal)
                else None,
                base_branch=item.proposal.base_branch
                if isinstance(item.proposal, PullRequestProposal)
                else None,
            )
            for item in state.pending
        ],
        grants=[
            PublicationScopeDTO(
                action=scope.action,
                repository=scope.target.repository,
                branch=scope.target.branch,
            )
            for scope in state.grants
        ],
    )
