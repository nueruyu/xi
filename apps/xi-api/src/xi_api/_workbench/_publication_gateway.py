from collections.abc import Callable

from xi_core.application.publication import (
    PublicationCandidate,
    PublicationDiff,
    PublicationGateway,
    PullRequestLink,
)
from xi_core.domain.publication import (
    PublicationProposal,
    PublicationTarget,
    PullRequestProposal,
)
from xi_core.domain.run import RunId
from xi_github import GitHubPullRequests

from ._repositories import PreparedRepository, remote_head
from ._workspace import GitWorkspace


class GitHubPublicationGateway(PublicationGateway):
    def __init__(
        self,
        workspace: Callable[[RunId], GitWorkspace],
        pull_requests: GitHubPullRequests,
    ) -> None:
        self._workspace = workspace
        self._pull_requests = pull_requests

    async def candidate(self, run_id: RunId, repository: str) -> PublicationCandidate:
        workspace = self._workspace(run_id)
        repo = await workspace.repository(repository)
        commit = await workspace.publishable_commit(repo)
        return PublicationCandidate(
            PublicationTarget(repo.source.slug, repo.branch),
            commit,
            repo.base_branch,
            await remote_head(repo) == commit,
        )

    async def _resolve(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> tuple[GitWorkspace, PreparedRepository]:
        workspace = self._workspace(run_id)
        repo = await workspace.repository(proposal.target.repository)
        if repo.branch != proposal.target.branch or (
            isinstance(proposal, PullRequestProposal)
            and repo.base_branch != proposal.base_branch
        ):
            raise ValueError("The publication target changed after approval.")
        return workspace, repo

    async def review_diff(
        self, run_id: RunId, proposal: PublicationProposal
    ) -> PublicationDiff:
        workspace = self._workspace(run_id)
        repo = await workspace.repository(proposal.target.repository)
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
        workspace, repo = await self._resolve(run_id, proposal)
        return await workspace.push(repo, expected_commit=proposal.commit)

    async def open_pull_request(
        self, run_id: RunId, proposal: PullRequestProposal
    ) -> PullRequestLink:
        _, repo = await self._resolve(run_id, proposal)
        if await remote_head(repo) != proposal.commit:
            raise ValueError("The remote branch changed after the PR was proposed.")
        result = await self._pull_requests.create(
            repo.source.slug,
            head=repo.branch,
            base=repo.base_branch,
            title=proposal.title,
            body=proposal.body,
            token=repo.token,
        )
        return PullRequestLink(result.url, result.title)
