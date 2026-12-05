import asyncio
import json
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from microsandbox import ExecTimeoutError
from persistent_storage import StorageLimits
from xi.application.tool_execution import ReadToolOutput, SearchToolOutput
from xi.application.workspace import ExecuteWorkspaceCommand
from xi.domain.run import Instruction, InstructionId, Run, RunId, RunRepository
from xi.domain.session import SessionId
from xi.domain.tool_execution import ToolExecutionId
from xi.infrastructure.pydantic_agent._command_output import CommandOutputExcerpt
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.workbench import GitWorkspace, WorkspaceCommandExecutor
from xi_sandbox import AsyncOutputChunk, Environment

_RUN = RunId("run")
_SESSION = SessionId("session")
_EXECUTION = ToolExecutionId("execution")
_LIMITS = StorageLimits(8 << 20, 16 << 20, 32 << 20, 0, 20)


def _runs() -> RunRepository:
    runs = MagicMock(spec=RunRepository)
    run = Run.queue(
        _RUN, _SESSION, Instruction(InstructionId("instruction"), "build", "now")
    )
    other = Run.queue(
        RunId("other"),
        SessionId("other"),
        Instruction(InstructionId("other"), "build", "now"),
    )

    def find_run(run_id: RunId) -> Run:
        return run if run_id == _RUN else other

    runs.get = AsyncMock(side_effect=find_run)
    return runs


async def test_large_command_finishes_and_omitted_bytes_are_retrievable(
    tmp_path: Path,
) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    runs = _runs()
    environment = MagicMock(spec=Environment)
    payload = b"start\n" + b"x" * (2 << 20) + b"\nneedle\n" + b"y" * 8192 + b"end"

    async def stream(
        argv: Sequence[str],
        *,
        cwd: str,
        timeout: float,
        on_output: AsyncOutputChunk,
    ) -> int:
        for offset in range(0, len(payload), 65536):
            await on_output("stdout", payload[offset : offset + 65536])
        await on_output("stderr", b"\x00\xffwarning")
        return 0

    environment.execute_stream = AsyncMock(side_effect=stream)
    workspace = GitWorkspace(environment, {})
    command = ExecuteWorkspaceCommand(
        runs, WorkspaceCommandExecutor(lambda _: workspace, store).execute
    )
    excerpt = CommandOutputExcerpt()
    result = await command.execute(
        _RUN, _EXECUTION, "build", receive_output=excerpt.receive
    )
    detail = excerpt.render(result)
    assert result.exit_code == 0
    assert result.storage.status == "complete"
    assert result.storage.stdout_bytes == len(payload)
    assert result.storage.stdout_saved_bytes == len(payload)
    assert str(detail["stdout"]).startswith("start")
    assert str(detail["stdout"]).endswith("end")
    assert "needle" not in str(detail["stdout"])
    assert len(json.dumps(detail)) < 9000
    environment.execute.assert_not_called()

    reopened = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    search = SearchToolOutput(reopened, runs)
    [offset] = await search.execute(_RUN, _EXECUTION.value, "stdout", "needle")
    read = ReadToolOutput(reopened, runs)
    page = await read.execute(_RUN, _EXECUTION.value, "stdout", offset, 6)
    assert page.data == b"needle"
    assert (
        await read.execute(_RUN, _EXECUTION.value, "stderr", 0, 100)
    ).data == b"\x00\xffwarning"
    with pytest.raises(ValueError, match="not found"):
        await read.execute(RunId("other"), _EXECUTION.value, "stdout", 0, 8)
    await reopened.delete(_SESSION)
    assert not (tmp_path / "outputs" / _SESSION.value).exists()


async def test_quota_does_not_stop_capture_or_drop_diagnostics(tmp_path: Path) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", StorageLimits(4, 16, 32, 0, 10))
    environment = MagicMock(spec=Environment)

    async def stream(
        argv: Sequence[str],
        *,
        cwd: str,
        timeout: float,
        on_output: AsyncOutputChunk,
    ) -> int:
        await on_output("stdout", b"1234")
        await on_output("stdout", b"discarded")
        await on_output("stderr", b"err")
        return 0

    environment.execute_stream = AsyncMock(side_effect=stream)
    command = ExecuteWorkspaceCommand(
        _runs(),
        WorkspaceCommandExecutor(
            lambda _: GitWorkspace(environment, {}), store
        ).execute,
    )
    excerpt = CommandOutputExcerpt()
    result = await command.execute(
        _RUN, _EXECUTION, "build", receive_output=excerpt.receive
    )
    assert result.exit_code == 0
    assert excerpt.render(result)["stdout"] == "1234discarded"
    summary = result.storage
    assert summary.status == "truncated"
    assert summary.stdout_saved_bytes == 4
    assert summary.stdout_bytes == 13
    assert summary.stderr_saved_bytes == 3
    assert (await store.read(_SESSION, _EXECUTION, "stdout", 0, 4)).data == b"1234"


async def test_cancellation_retains_partial_output(tmp_path: Path) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    received = asyncio.Event()

    environment = MagicMock(spec=Environment)

    async def stream(
        argv: Sequence[str],
        *,
        cwd: str,
        timeout: float,
        on_output: AsyncOutputChunk,
    ) -> int:
        await on_output("stderr", b"diagnostics")
        received.set()
        await asyncio.Event().wait()
        raise AssertionError("The command should be cancelled.")

    environment.execute_stream = AsyncMock(side_effect=stream)
    command = ExecuteWorkspaceCommand(
        _runs(),
        WorkspaceCommandExecutor(
            lambda _: GitWorkspace(environment, {}), store
        ).execute,
    )
    task = asyncio.create_task(command.execute(_RUN, _EXECUTION, "build"))
    await received.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError, match="Output reference: execution"):
        await task
    assert (
        await store.read(_SESSION, _EXECUTION, "stderr", 0, 100)
    ).data == b"diagnostics"


async def test_storage_failure_still_preserves_bounded_excerpt(tmp_path: Path) -> None:
    root = tmp_path / "outputs"
    root.write_text("not a directory")
    store = FileToolOutputStore(root, _LIMITS)
    excerpt = CommandOutputExcerpt()
    data = b"\x00" * 100_000 + b"end"
    environment = MagicMock(spec=Environment)

    async def stream(
        argv: Sequence[str],
        *,
        cwd: str,
        timeout: float,
        on_output: AsyncOutputChunk,
    ) -> int:
        await on_output("stdout", data)
        return 0

    environment.execute_stream = AsyncMock(side_effect=stream)
    command = ExecuteWorkspaceCommand(
        _runs(),
        WorkspaceCommandExecutor(
            lambda _: GitWorkspace(environment, {}), store
        ).execute,
    )
    result = await command.execute(
        _RUN, _EXECUTION, "build", receive_output=excerpt.receive
    )
    assert result.exit_code == 0
    summary = result.storage
    assert summary.status == "failed"
    assert summary.stdout_saved_bytes == 0
    assert summary.stdout_bytes == 100_003
    detail = excerpt.render(result)
    assert str(detail["stdout"]).endswith("end")
    assert len(json.dumps(detail["stdout"])) <= 4096


async def test_timed_out_command_retains_diagnostics(tmp_path: Path) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    runs = _runs()
    environment = MagicMock(spec=Environment)

    async def stream(
        argv: Sequence[str],
        *,
        cwd: str,
        timeout: float,
        on_output: AsyncOutputChunk,
    ) -> int:
        await on_output("stderr", b"last diagnostic")
        raise ExecTimeoutError("timed out")

    environment.execute_stream = AsyncMock(side_effect=stream)
    command = ExecuteWorkspaceCommand(
        runs,
        WorkspaceCommandExecutor(
            lambda _: GitWorkspace(environment, {}), store
        ).execute,
    )
    excerpt = CommandOutputExcerpt()
    result = await command.execute(
        _RUN, _EXECUTION, "build", receive_output=excerpt.receive
    )
    assert result.status == "timed_out"
    assert result.exit_code is None
    assert excerpt.render(result)["stderr"] == "last diagnostic"
    assert result.storage.status == "complete"
    page = await store.read(_SESSION, _EXECUTION, "stderr", 0, 100)
    assert page.data == b"last diagnostic"
