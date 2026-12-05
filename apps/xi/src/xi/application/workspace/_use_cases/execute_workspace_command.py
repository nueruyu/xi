import asyncio
from dataclasses import dataclass
from typing import Literal

from ....domain.exceptions import ConflictError
from ....domain.run import RunId, RunRepository
from ....domain.tool_execution import ToolExecutionId
from ...exceptions import CommandTimeoutError
from ...tool_execution import CapturedOutput, OutputStream, ToolOutputStore
from .._open_workspace import (
    ReceiveCommandOutput,
    ReportCommandOutput,
    ResolveWorkspace,
)


CommandStatus = Literal["exited", "timed_out", "failed"]


@dataclass(frozen=True, slots=True)
class CommandResult:
    execution_id: ToolExecutionId
    exit_code: int | None
    captured: CapturedOutput
    status: CommandStatus = "exited"
    error: str | None = None


class ExecuteWorkspaceCommand:
    def __init__(
        self, workspace: ResolveWorkspace, runs: RunRepository, outputs: ToolOutputStore
    ) -> None:
        self._workspace = workspace
        self._runs = runs
        self._outputs = outputs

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
        workspace = self._workspace(run_id)
        run = await self._runs.get(run_id)
        if run is None:
            raise ConflictError("Run not found.")
        async with self._outputs.capture(run.session_id, execution_id) as capture:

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
        return CommandResult(execution_id, exit_code, summary, status, error)
