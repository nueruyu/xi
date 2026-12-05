import asyncio

from ....domain.run import RunId
from ...exceptions import CommandTimeoutError
from ...tool_execution import CaptureToolOutput
from .._open_workspace import (
    CommandOutput,
    CommandStatus,
    ReportCommandOutput,
    ResolveWorkspace,
)


class ExecuteWorkspaceCommand:
    def __init__(
        self, workspace: ResolveWorkspace, archive: CaptureToolOutput | None = None
    ) -> None:
        self._workspace = workspace
        self._archive = archive

    async def execute(
        self,
        run_id: RunId,
        command: str,
        repository: str | None = None,
        *,
        report_output: ReportCommandOutput | None = None,
        call_id: str | None = None,
    ) -> CommandOutput:
        workspace = self._workspace(run_id)
        if self._archive is None or call_id is None:
            return await workspace.execute_command(
                command, repository, report_output=report_output
            )
        async with self._archive.capture(run_id, call_id) as (execution_id, capture):
            status: CommandStatus = "exited"
            exit_code: int | None = None
            error: str | None = None
            try:
                exit_code = await workspace.stream_command(
                    command,
                    repository,
                    receive_output=capture.receive,
                    report_output=report_output,
                )
            except CommandTimeoutError:
                status, error = "timed_out", "Command timed out."
            except asyncio.CancelledError as exc:
                output = capture.summary()
                raise asyncio.CancelledError(
                    f"Command cancelled. Output reference: {execution_id.value}. "
                    f"Storage: {output.status}. Saved stdout: "
                    f"{output.stdout_saved_bytes} bytes; "
                    f"stderr: {output.stderr_saved_bytes} bytes."
                ) from exc
            except (RuntimeError, ValueError) as exc:
                status, error = "failed", str(exc)
            summary = capture.summary()
        return CommandOutput(
            exit_code,
            summary.stdout,
            summary.stderr,
            execution_id,
            summary,
            status,
            error,
        )
