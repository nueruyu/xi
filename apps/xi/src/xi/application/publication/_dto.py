from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...domain.publication import (
    MetadataProposal,
    PublicationAction,
    PublicationScope,
    PublicationTarget,
    PullRequestProposal,
)
from ...domain.session import ManagedBranch, ManagedPullRequest, ManagedTarget
from ._authorization_service import PublicationApprovalState
from ._confirmation import ApprovalDecision


class PublicationScopeDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: PublicationAction
    repository: str
    branch: str
    number: int | None = None
    comment_id: str | None = None

    def scope(self) -> PublicationScope:
        return PublicationScope(
            self.action,
            PublicationTarget(
                self.repository, self.branch, self.number, self.comment_id
            ),
        )


class PublicationProposalDTO(PublicationScopeDTO):
    can_grant: bool = True
    id: str
    run_id: str
    commit: str
    title: str | None
    body: str | None
    base_branch: str | None
    operation: str | None = None
    changes: str | None = None


class ManagedTargetDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository: str
    branch: str | None = Field(default=None, min_length=1)
    number: int | None = Field(default=None, gt=0, strict=True)

    @model_validator(mode="after")
    def validate_target(self) -> "ManagedTargetDTO":
        if (self.branch is None) == (self.number is None):
            raise ValueError("Select exactly one branch or pull request.")
        return self

    def target(self) -> ManagedTarget:
        if self.branch is not None:
            return ManagedBranch(self.repository, self.branch)
        assert self.number is not None
        return ManagedPullRequest(self.repository, self.number)


class SetManagedTargetRequest(ManagedTargetDTO):
    managed: bool


class PublicationApprovalsDTO(BaseModel):
    pending: list[PublicationProposalDTO]
    grants: list[PublicationScopeDTO]
    managed_targets: list[ManagedTargetDTO]


class PublicationDiffDTO(BaseModel):
    base_commit: str
    commit: str
    patch: str


class DecidePublicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ApprovalDecision


def approvals_dto(
    state: PublicationApprovalState, targets: tuple[ManagedTarget, ...]
) -> PublicationApprovalsDTO:
    return PublicationApprovalsDTO(
        pending=[
            PublicationProposalDTO(
                id=item.id,
                can_grant=item.can_grant,
                run_id=item.run_id.value,
                action=item.proposal.scope.action,
                repository=item.proposal.target.repository,
                branch=item.proposal.target.branch,
                number=item.proposal.target.number,
                comment_id=item.proposal.target.comment_id,
                operation=item.proposal.operation
                if isinstance(item.proposal, MetadataProposal)
                else None,
                changes=item.proposal.changes
                if isinstance(item.proposal, MetadataProposal)
                else None,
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
                number=scope.target.number,
                comment_id=scope.target.comment_id,
            )
            for scope in state.grants
        ],
        managed_targets=[
            ManagedTargetDTO(repository=target.repository, branch=target.branch)
            if isinstance(target, ManagedBranch)
            else ManagedTargetDTO(repository=target.repository, number=target.number)
            for target in targets
        ],
    )
