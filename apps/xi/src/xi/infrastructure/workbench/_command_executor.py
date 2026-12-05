import asyncio
from collections.abc import Callable

from microsandbox import ExecTimeoutError

from ...application.tool_execution import OutputStream
from ...application.workspace import (
    CommandExecutor,
    CommandResult,
    CommandStatus,
    ReceiveCommandOutput,
    ReportCommandOutput,
)
from ...domain.run import RunId
from ...domain.session import SessionId
from ...domain.tool_execution import ToolExecutionId
from ..tool_output import FileToolOutputStore
from ._workspace import GitWorkspace


class WorkspaceCommandExecutor(CommandExecutor):
    def __init__(
        self, workspace: Callable[[RunId], GitWorkspace], outputs: FileToolOutputStore
    ) -> None:
        self._workspace = workspace
        self._outputs = outputs

    async def execute(
        self,
        run_id: RunId,
        session_id: SessionId,
        execution_id: ToolExecutionId,
        command: str,
        repository: str | None,
        *,
        receive_output: ReceiveCommandOutput | None = None,
        report_output: ReportCommandOutput | None = None,
    ) -> CommandResult:
        workspace = self._workspace(run_id)
        async with self._outputs.capture(session_id, execution_id) as capture:

            async def receive(stream: OutputStream, data: bytes) -> None:
                if receive_output is not None:
                    await receive_output(stream, data)
                await capture.receive(stream, data)

            status: CommandStatus = "exited"
            exit_code: int | None = None
            error: str | None = None
            try:
                exit_code = await workspace.stream_command(
                    command,
                    repository,
                    receive_output=receive,
                    report_output=report_output,
                )
            except ExecTimeoutError:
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
            storage = capture.summary()
        return CommandResult(execution_id, exit_code, storage, status, error)
