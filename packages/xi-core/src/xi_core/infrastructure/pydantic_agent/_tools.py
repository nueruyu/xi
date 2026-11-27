import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

from pydantic_ai import ModelRetry

from ...application.run import RunPublication
from ...domain.run import (
    PublicationProposal,
    PublicationResult,
    PublicationScope,
    RunId,
)
from ...shell import Shell
from ...workspace import Workspace
from ..github import GitHubPullRequests, PreparedRepository
from ..microsandbox import ActiveWorkspace
from ._activity import ActivityReporter

_T = TypeVar("_T")


async def _settle_write(operation: Coroutine[Any, Any, _T]) -> _T:
    task = asyncio.create_task(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # Record the result of a write already in flight before releasing the workspace.
        await task
        raise


class CodingTools:
    def __init__(
        self,
        workspace: ActiveWorkspace,
        run_id: RunId,
        pull_requests: GitHubPullRequests,
        activity: ActivityReporter,
        publication: RunPublication | None,
    ) -> None:
        self._workspace = workspace
        self._run_id = run_id
        self._pull_requests = pull_requests
        self._activity = activity
        self._publication = publication

    async def shell(
        self, command: str, repository: str | None = None
    ) -> dict[str, str | int]:
        """Execute a shell command only inside the session's VM."""
        try:
            path = (
                "/workspace"
                if repository is None
                else self._workspace.repository(repository).guest_path
            )
            result = await Shell(
                self._workspace.environment, Workspace(path), timeout=120
            ).execute(command)
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        return {
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    async def commit(self, repository: str, message: str) -> str:
        """Commit the selected repository's changes on this session's branch."""
        try:
            sha = await self._workspace.commit(repository, message)
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        await self._activity.write("commit", sha, detail=message, repo=repository)
        return sha

    async def _push(
        self, publication: RunPublication, repo: PreparedRepository, commit: str
    ) -> str:
        sha = await self._workspace.push(repo, expected_commit=commit)
        scope = PublicationScope("push", repo.source.slug, repo.branch)
        await publication.record(PublicationResult(self._run_id, scope, sha))
        return sha

    async def push(self, repository: str) -> str:
        """Request approval and push the selected session branch to GitHub."""
        publication = self._publication
        if publication is None:
            raise ModelRetry("Publication is unavailable.")
        try:
            repo = self._workspace.repository(repository)
            commit = await self._workspace.publishable_commit(repo)
            scope = PublicationScope("push", repo.source.slug, repo.branch)
            if not await publication.request(PublicationProposal(scope, commit)):
                return "The user denied this push. Nothing was pushed. Do not retry."
            return await _settle_write(self._push(publication, repo, commit))
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error

    async def create_pull_request(self, repository: str, title: str, body: str) -> str:
        """Request approval to push and open or reuse the session's pull request."""
        publication = self._publication
        if publication is None:
            raise ModelRetry("Publication is unavailable.")
        try:
            title = title.strip()
            if not title:
                raise ValueError("A pull request title is required.")
            repo = self._workspace.repository(repository)
            commit = await self._workspace.publishable_commit(repo)
            scope = PublicationScope("pull_request", repo.source.slug, repo.branch)
            proposal = PublicationProposal(scope, commit, title, body, repo.base_branch)
            if not await publication.request(proposal):
                return "The user denied this PR. Nothing was pushed. Do not retry."
            sha = await _settle_write(self._push(publication, repo, commit))

            async def open_pr() -> str:
                url = await self._pull_requests.create(repo, title, body)
                await publication.record(
                    PublicationResult(self._run_id, scope, sha, url, title)
                )
                return url

            return await _settle_write(open_pr())
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
