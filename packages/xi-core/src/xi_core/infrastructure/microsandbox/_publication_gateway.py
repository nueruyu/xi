from ...application.publication import (
    PublicationCandidate,
    PublicationGateway,
    PullRequestLink,
)
from ...domain.publication import (
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
)
from ...domain.run import RunId
from ..github import GitHubPullRequests, PreparedRepository
from ._workspaces import ActiveWorkspace, MicrosandboxWorkspaces


class MicrosandboxPublicationGateway(PublicationGateway):
    def __init__(
        self, workspaces: MicrosandboxWorkspaces, pull_requests: GitHubPullRequests
    ) -> None:
        self._workspaces = workspaces
        self._pull_requests = pull_requests

    async def candidate(self, run_id: RunId, repository: str) -> PublicationCandidate:
        workspace = self._workspaces.attached(run_id)
        repo = workspace.repository(repository)
        return PublicationCandidate(
            PublicationTarget(repo.source.slug, repo.branch),
            await workspace.publishable_commit(repo),
            repo.base_branch,
        )

    def _resolve(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> tuple[ActiveWorkspace, PreparedRepository]:
        workspace = self._workspaces.attached(run_id)
        repo = workspace.repository(proposal.target.repository)
        if repo.branch != proposal.target.branch or (
            isinstance(proposal, PullRequestProposal)
            and repo.base_branch != proposal.base_branch
        ):
            raise ValueError("The publication target changed after approval.")
        return workspace, repo

    async def push(self, run_id: RunId, proposal: PublicationProposal) -> str:
        workspace, repo = self._resolve(run_id, proposal)
        return await workspace.push(repo, expected_commit=proposal.commit)

    async def open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal
    ) -> PullRequestLink:
        _, repo = self._resolve(run_id, proposal)
        result = await self._pull_requests.create(repo, proposal.title, proposal.body)
        return PullRequestLink(result.url, result.title)
