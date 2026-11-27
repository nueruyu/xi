from pydantic import BaseModel, ConfigDict

from ...domain.run import PublicationAction, PublicationScope
from ._approvals import ApprovalDecision, PublicationApprovalState


class PublicationScopeDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: PublicationAction
    repository: str
    branch: str

    def scope(self) -> PublicationScope:
        return PublicationScope(self.action, self.repository, self.branch)


class PublicationProposalDTO(PublicationScopeDTO):
    id: str
    run_id: str
    commit: str
    title: str | None
    body: str | None
    base_branch: str | None


class PublicationApprovalsDTO(BaseModel):
    pending: list[PublicationProposalDTO]
    grants: list[PublicationScopeDTO]


class DecidePublicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ApprovalDecision


def approvals_dto(state: PublicationApprovalState) -> PublicationApprovalsDTO:
    return PublicationApprovalsDTO(
        pending=[
            PublicationProposalDTO(
                id=item.id,
                run_id=item.run_id.value,
                action=item.proposal.scope.action,
                repository=item.proposal.scope.repository,
                branch=item.proposal.scope.branch,
                commit=item.proposal.commit,
                title=item.proposal.title,
                body=item.proposal.body,
                base_branch=item.proposal.base_branch,
            )
            for item in state.pending
        ],
        grants=[
            PublicationScopeDTO(
                action=scope.action, repository=scope.repository, branch=scope.branch
            )
            for scope in state.grants
        ],
    )
