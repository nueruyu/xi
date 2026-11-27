from dataclasses import dataclass

from pydantic_ai import ModelRetry

from ...application.publication import PublishChanges
from ...application.workspace import CommitChanges, ExecuteWorkspaceCommand
from ...domain.run import RunId


@dataclass(frozen=True, slots=True)
class CodingTools:
    workspace_command: ExecuteWorkspaceCommand
    commit_changes: CommitChanges
    publication: PublishChanges | None = None

    def for_run(self, run_id: RunId) -> "_RunTools":
        return _RunTools(run_id, self)


@dataclass(frozen=True, slots=True)
class _RunTools:
    _run_id: RunId
    _tools: CodingTools

    @property
    def can_request_publication(self) -> bool:
        return self._tools.publication is not None

    async def shell(
        self, command: str, repository: str | None = None
    ) -> dict[str, str | int]:
        """Execute a shell command only inside the session's VM."""
        try:
            output = await self._tools.workspace_command.execute(
                self._run_id, command, repository
            )
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        return {
            "exit_code": output.exit_code,
            "stdout": output.stdout,
            "stderr": output.stderr,
        }

    async def commit(self, repository: str, message: str) -> str:
        """Commit the selected repository's changes on this session's branch."""
        try:
            return await self._tools.commit_changes.execute(
                self._run_id, repository, message
            )
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error

    async def push(self, repository: str) -> str:
        """Request approval and push the selected session branch to GitHub."""
        if self._tools.publication is None:
            raise ModelRetry("Publication is unavailable.")
        try:
            result = await self._tools.publication.push(self._run_id, repository)
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        return (
            "The user denied this push. Nothing was pushed. Do not retry."
            if result is None
            else result
        )

    async def create_pull_request(self, repository: str, title: str, body: str) -> str:
        """Request approval to push and open or reuse the session's pull request."""
        if self._tools.publication is None:
            raise ModelRetry("Publication is unavailable.")
        try:
            result = await self._tools.publication.open_pull_request(
                self._run_id, repository, title, body
            )
        except (ValueError, RuntimeError) as error:
            raise ModelRetry(str(error)) from error
        return (
            "The user denied this PR. Nothing was pushed. Do not retry."
            if result is None
            else result
        )
