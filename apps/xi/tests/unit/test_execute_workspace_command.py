from unittest.mock import AsyncMock, MagicMock

import pytest
from xi.application.tool_execution import OutputStorageResult
from xi.application.workspace import (
    CommandExecutor,
    CommandResult,
    ExecuteWorkspaceCommand,
)
from xi.domain.exceptions import ConflictError
from xi.domain.run import Instruction, InstructionId, Run, RunId, RunRepository
from xi.domain.session import SessionId
from xi.domain.tool_execution import ToolExecutionId


async def test_command_use_case_passes_trusted_identity_to_executor() -> None:
    run_id = RunId("run")
    session_id = SessionId("session")
    execution_id = ToolExecutionId("execution")
    run = Run.queue(
        run_id, session_id, Instruction(InstructionId("instruction"), "build", "now")
    )
    runs = MagicMock(spec=RunRepository)
    runs.get = AsyncMock(return_value=run)
    result = CommandResult(
        execution_id, 0, OutputStorageResult(4, 0, 4, 0, "complete", None)
    )
    executor = MagicMock(spec=CommandExecutor)
    executor.execute.return_value = result
    receive = AsyncMock()
    report = AsyncMock()
    command = ExecuteWorkspaceCommand(runs, executor)
    assert (
        await command.execute(
            run_id,
            execution_id,
            "build",
            "owner/repo",
            receive_output=receive,
            report_output=report,
        )
        == result
    )
    executor.execute.assert_awaited_once_with(
        run_id,
        session_id,
        execution_id,
        "build",
        "owner/repo",
        receive_output=receive,
        report_output=report,
    )


async def test_command_does_not_execute_without_a_run() -> None:
    runs = MagicMock(spec=RunRepository)
    runs.get = AsyncMock(return_value=None)
    executor = MagicMock(spec=CommandExecutor)
    command = ExecuteWorkspaceCommand(runs, executor)
    with pytest.raises(ConflictError, match="Run not found"):
        await command.execute(RunId("missing"), ToolExecutionId("execution"), "build")
    executor.execute.assert_not_awaited()
