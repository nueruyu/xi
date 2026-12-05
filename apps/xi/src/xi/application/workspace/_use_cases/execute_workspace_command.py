from ....domain.exceptions import ConflictError
from ....domain.run import RunId, RunRepository
from ....domain.tool_execution import ToolExecutionId
from .._command import (
    CommandResult,
    ExecuteCommand,
    ReceiveCommandOutput,
    ReportCommandOutput,
)


class ExecuteWorkspaceCommand:
    def __init__(self, runs: RunRepository, execute_command: ExecuteCommand) -> None:
        self._runs = runs
        self._execute_command = execute_command

    async def execute(
        self,
        run_id: RunId,
        execution_id: ToolExecutionId,
        command: str,
        repository: str | None = None,
        *,
        receive_output: ReceiveCommandOutput | None = None,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandResult:
        run = await self._runs.get(run_id)
        if run is None:
            raise ConflictError("Run not found.")
        return await self._execute_command(
            run.id,
            run.session_id,
            execution_id,
            command,
            repository,
            receive_output,
            report_output,
        )
