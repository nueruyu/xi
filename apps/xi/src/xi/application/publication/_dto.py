import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ...domain.publication import (
    BranchTarget,
    CommentTarget,
    IssueTarget,
    MetadataProposal,
    PublicationAction,
    PublicationScope,
    PublicationTarget,
    PullRequestProposal,
    PullRequestTarget,
    RepositoryTarget,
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
        target: PublicationTarget
        if self.action in ("push", "pull_request", "manage_branch"):
            if self.number is not None or self.comment_id is not None:
                raise ValueError("Branch operations require a branch target.")
            target = BranchTarget(self.repository, self.branch)
        elif self.action in (
            "pull_request_update",
            "pull_request_merge",
            "manage_pull_request",
        ):
            if self.branch or self.number is None or self.comment_id is not None:
                raise ValueError("Pull request operations require a PR number.")
            target = PullRequestTarget(self.repository, self.number)
        elif self.action == "comment_write":
            if self.branch or self.number is None:
                raise ValueError("Comment operations require an issue or PR number.")
            target = CommentTarget(self.repository, self.number, self.comment_id)
        elif self.action == "issue_write" and self.number is not None:
            if self.branch or self.comment_id is not None:
                raise ValueError("Issue operations require an issue number.")
            target = IssueTarget(self.repository, self.number)
        else:
            if self.branch or self.number is not None or self.comment_id is not None:
                raise ValueError("Repository operations require a repository target.")
            target = RepositoryTarget(self.repository)
        return PublicationScope(self.action, target)

    @classmethod
    def from_scope(cls, scope: PublicationScope) -> "PublicationScopeDTO":
        target = scope.target
        return cls(
            action=scope.action,
            repository=target.repository,
            branch=target.branch if isinstance(target, BranchTarget) else "",
            number=target.number
            if isinstance(target, (PullRequestTarget, IssueTarget, CommentTarget))
            else None,
            comment_id=target.comment_id if isinstance(target, CommentTarget) else None,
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
                **PublicationScopeDTO.from_scope(item.proposal.scope).model_dump(),
                operation=item.proposal.operation
                if isinstance(item.proposal, MetadataProposal)
                else None,
                changes=json.dumps(item.proposal.changes, ensure_ascii=False, indent=2)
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
                else item.proposal.merge_preview.base_branch
                if isinstance(item.proposal, MetadataProposal)
                and item.proposal.merge_preview is not None
                else None,
            )
            for item in state.pending
        ],
        grants=[PublicationScopeDTO.from_scope(scope) for scope in state.grants],
        managed_targets=[
            ManagedTargetDTO(repository=target.repository, branch=target.branch)
            if isinstance(target, ManagedBranch)
            else ManagedTargetDTO(repository=target.repository, number=target.number)
            for target in targets
        ],
    )
