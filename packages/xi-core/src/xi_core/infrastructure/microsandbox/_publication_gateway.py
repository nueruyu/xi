from ...application.publication import (
    PublicationCandidate,
    PublicationDiff,
    PublicationGateway,
    PullRequestLink,
)
from ...domain.publication import (
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
)
from ...domain.run import RunId
from ..github import GitHubPullRequests, PreparedRepository, remote_head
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
        commit = await workspace.publishable_commit(repo)
        return PublicationCandidate(
            PublicationTarget(repo.source.slug, repo.branch),
            commit,
            repo.base_branch,
            await remote_head(repo) == commit,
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

    async def review_diff(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> PublicationDiff:
        workspace = self._workspaces.attached(run_id)
        repo = workspace.repository(proposal.target.repository)
        result = await workspace.environment.execute(
            (
                "git",
                "--no-replace-objects",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                repo.base,
                proposal.commit,
                "--",
            ),
            cwd=repo.guest_path,
            timeout=30,
            max_output_bytes=1024 * 1024,
        )
        if result.exit_code:
            raise RuntimeError("Git could not read the proposed commit.")
        return PublicationDiff(
            repo.base, result.stdout.decode("utf-8", errors="replace")
        )

    async def push(self, run_id: RunId, proposal: PublicationProposal) -> str:
        workspace, repo = self._resolve(run_id, proposal)
        return await workspace.push(repo, expected_commit=proposal.commit)

    async def open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal
    ) -> PullRequestLink:
        _, repo = self._resolve(run_id, proposal)
        if await remote_head(repo) != proposal.commit:
            raise ValueError("The remote branch changed after the PR was proposed.")
        result = await self._pull_requests.create(repo, proposal.title, proposal.body)
        return PullRequestLink(result.url, result.title)
