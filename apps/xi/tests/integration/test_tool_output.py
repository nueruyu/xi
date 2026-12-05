import asyncio
import json
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from microsandbox import ExecTimeoutError
from persistent_storage import StorageLimits
from xi.application.run import RecordedToolCall, RunQueryService
from xi.application.tool_execution import (
    CaptureToolOutput,
    ReadToolOutput,
    SearchToolOutput,
)
from xi.application.workspace import ExecuteWorkspaceCommand
from xi.domain.run import Instruction, InstructionId, Run, RunId, RunRepository
from xi.domain.session import SessionId
from xi.domain.tool_execution import ToolExecutionId
from xi.infrastructure.pydantic_agent._tools import _command_result
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.workbench import GitWorkspace
from xi_sandbox import AsyncOutputChunk, Environment

_RUN = RunId("run")
_SESSION = SessionId("session")
_EXECUTION = ToolExecutionId("execution")
_CALL = "call"
_LIMITS = StorageLimits(8 << 20, 16 << 20, 32 << 20, 0, 20)


def _runs_and_queries() -> tuple[RunRepository, RunQueryService]:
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
    queries = MagicMock(spec=RunQueryService)
    queries.tool_calls = AsyncMock(
        return_value=[RecordedToolCall(_CALL, "shell", _EXECUTION)]
    )
    return runs, queries


async def test_large_command_finishes_and_omitted_bytes_are_retrievable(
    tmp_path: Path,
) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    runs, queries = _runs_and_queries()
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
        lambda _: workspace, CaptureToolOutput(store, runs, queries)
    )
    result = await command.execute(_RUN, "build", call_id=_CALL)
    assert result.exit_code == 0
    assert result.captured is not None
    assert result.captured.status == "complete"
    assert result.captured.stdout_bytes == len(payload)
    assert result.captured.stdout_saved_bytes == len(payload)
    assert result.stdout.startswith("start") and result.stdout.endswith("end")
    assert "needle" not in result.stdout
    assert len(json.dumps(_command_result(result))) < 9000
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
    async with store.capture(_SESSION, _EXECUTION) as capture:
        await capture.receive("stdout", b"1234")
        await capture.receive("stdout", b"discarded")
        await capture.receive("stderr", b"err")
        summary = capture.summary()
    assert summary.status == "truncated"
    assert summary.stdout_saved_bytes == 4
    assert summary.stdout_bytes == 13
    assert summary.stdout.endswith("discarded")
    assert summary.stderr_saved_bytes == 3
    assert (await store.read(_SESSION, _EXECUTION, "stdout", 0, 4)).data == b"1234"


async def test_cancellation_retains_partial_output(tmp_path: Path) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    received = asyncio.Event()

    async def process() -> None:
        async with store.capture(_SESSION, _EXECUTION) as capture:
            await capture.receive("stderr", b"diagnostics")
            received.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(process())
    await received.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (
        await store.read(_SESSION, _EXECUTION, "stderr", 0, 100)
    ).data == b"diagnostics"


async def test_storage_failure_still_preserves_bounded_excerpt(tmp_path: Path) -> None:
    root = tmp_path / "outputs"
    root.write_text("not a directory")
    store = FileToolOutputStore(root, _LIMITS)
    async with store.capture(_SESSION, _EXECUTION) as capture:
        await capture.receive("stdout", b"\x00" * 100_000 + b"end")
        summary = capture.summary()
    assert summary.status == "failed"
    assert summary.stdout_saved_bytes == 0
    assert summary.stdout_bytes == 100_003
    assert summary.stdout.endswith("end")
    assert len(json.dumps(summary.stdout)) <= 4096


async def test_timed_out_command_retains_diagnostics(tmp_path: Path) -> None:
    store = FileToolOutputStore(tmp_path / "outputs", _LIMITS)
    runs, queries = _runs_and_queries()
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
        lambda _: GitWorkspace(environment, {}),
        CaptureToolOutput(store, runs, queries),
    )
    result = await command.execute(_RUN, "build", call_id=_CALL)
    assert result.status == "timed_out"
    assert result.exit_code is None
    assert result.stderr == "last diagnostic"
    assert result.captured is not None
    assert result.captured.status == "complete"
    page = await store.read(_SESSION, _EXECUTION, "stderr", 0, 100)
    assert page.data == b"last diagnostic"
