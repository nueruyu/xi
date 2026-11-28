import json

from ....domain.run import RunId
from ...run import RecordRunObservation, ToolProgress
from .._open_workspace import CommandOutput, ResolveWorkspace


class ExecuteWorkspaceCommand:
    def __init__(
        self,
        workspace: ResolveWorkspace,
        observations: RecordRunObservation | None = None,
    ) -> None:
        self._workspace = workspace
        self._observations = observations

    async def execute(
        self,
        run_id: RunId,
        command: str,
        repository: str | None = None,
        *,
        invocation_id: str | None = None,
    ) -> CommandOutput:
        workspace = self._workspace(run_id)
        observations = self._observations
        if not invocation_id or observations is None:
            return await workspace.execute_command(command, repository)

        async def report(stdout: str, stderr: str) -> None:
            await observations.execute(
                run_id,
                ToolProgress(
                    "shell",
                    invocation_id,
                    json.dumps(
                        {"stdout": stdout, "stderr": stderr}, ensure_ascii=False
                    ),
                ),
            )

        return await workspace.execute_command(
            command, repository, report_output=report
        )
