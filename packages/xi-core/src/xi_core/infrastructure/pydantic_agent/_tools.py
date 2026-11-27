from pydantic_ai import ModelRetry

from ...domain.session import Run
from ...shell import Shell
from ...workspace import Workspace
from ..github import GitHubPullRequests
from ..microsandbox import ActiveWorkspace
from ._activity import RunActivity


class CodingTools:
    def __init__(
        self,
        workspace: ActiveWorkspace,
        run: Run,
        pull_requests: GitHubPullRequests,
        activity: RunActivity,
    ) -> None:
        self._workspace = workspace
        self._run = run
        self._pull_requests = pull_requests
        self._activity = activity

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

    async def push(self, repository: str) -> str:
        """Push committed changes to this session's branch on GitHub."""
        if not self._run.can_push:
            raise ModelRetry("The user did not authorize a push.")
        try:
            sha = await self._workspace.push(repository)
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        await self._activity.write("pushed", sha, repo=repository)
        return sha

    async def create_pull_request(self, repository: str, title: str, body: str) -> str:
        """Push committed changes and create or retrieve the session's pull request."""
        if not self._run.can_open_pull_request:
            raise ModelRetry("The user did not authorize a pull request.")
        try:
            repo = self._workspace.repository(repository)
            sha = await self._workspace.push(repository)
            await self._activity.write("pushed", sha, repo=repository)
            url = await self._pull_requests.create(repo, title, body)
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        await self._activity.write("pull_request", url, detail=title, repo=repository)
        return url
