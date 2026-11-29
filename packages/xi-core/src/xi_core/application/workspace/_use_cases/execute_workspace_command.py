import json
from collections.abc import Callable

from ....domain.run import RunId
from ...run import RecordRunObservation, ToolProgress
from .._open_workspace import CommandOutput, CommandOutputChunk, ResolveWorkspace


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
        on_output: CommandOutputChunk | None = None,
        progress_target: Callable[[], tuple[str, str] | None] | None = None,
    ) -> CommandOutput:
        workspace = self._workspace(run_id)
        observations = self._observations
        if observations is None or (progress_target is None and not invocation_id):
            return await workspace.execute_command(
                command, repository, on_output=on_output
            )

        async def report(stdout: str, stderr: str) -> None:
            target = progress_target() if progress_target else ("shell", invocation_id)
            if not target or not target[1]:
                return
            await observations.execute(
                run_id,
                ToolProgress(
                    target[0],
                    target[1],
                    json.dumps(
                        {"stdout": stdout, "stderr": stderr}, ensure_ascii=False
                    ),
                ),
            )

        return await workspace.execute_command(
            command, repository, report_output=report, on_output=on_output
        )
