import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest
from xi_core.application.run import ExecutionObservation, ToolError, ToolExecutions
from xi_core.domain.run import RunId
from xi_core.infrastructure.runtime import AsyncToolTasks


def _executions(events: list[ExecutionObservation] | None = None) -> ToolExecutions:
    async def observe(event: ExecutionObservation) -> None:
        if events is not None:
            events.append(event)

    return ToolExecutions(RunId("run"), AsyncToolTasks(), observe, str)


async def test_wait_for_selected_or_next_execution_without_repeating_work() -> None:
    executions = _executions()
    first, second = asyncio.Event(), asyncio.Event()
    executions.submit("one", "read_file", first.wait)
    executions.submit("two", "web_search", second.wait)
    assert await executions.wait(None, 0) == [
        executions.receipt("one"),
        executions.receipt("two"),
    ]

    selected = asyncio.create_task(executions.wait(["one", "one"], None))
    next_completion = asyncio.create_task(executions.wait(None, None))
    await asyncio.sleep(0)
    second.set()
    async with asyncio.timeout(1):
        assert await next_completion == [
            executions.receipt("one"),
            executions.receipt("two"),
        ]
        assert (
            executions.receipt("two")["status"] == "completed" and not selected.done()
        )
        first.set()
        assert await selected == [executions.receipt("one")]
    assert executions.receipt("one")["status"] == "completed"
    assert await executions.wait(None, None) == []
    with pytest.raises(ValueError, match="Unknown"):
        await _executions().wait(["one"], 0)


async def test_close_cancels_queued_and_active_work_and_retains_failure_state() -> None:
    events: list[ExecutionObservation] = []
    executions = _executions(events)
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def active() -> None:
        try:
            started.set()
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def fail() -> None:
        raise RuntimeError("tool failed")

    executions.submit("one", "active", active)
    task = executions.submit("two", "fail", fail)
    with pytest.raises(RuntimeError, match="tool failed"):
        await task
    await started.wait()
    executions.submit("three", "queued", asyncio.Event().wait)
    await executions.close()
    assert stopped.is_set()
    assert (
        executions.receipt("one")["status"]
        == executions.receipt("three")["status"]
        == "cancelled"
    )
    assert executions.receipt("two")["status"] == "failed"
    assert await executions.wait(["three"], None) == [executions.receipt("three")]
    await executions.close()
    assert sorted(
        e.call_id for e in events if isinstance(e, ToolError) and e.call_id
    ) == ["one", "three", "two"]


async def test_failed_admission_settles_the_original_call_without_starting_work() -> (
    None
):
    events: list[ExecutionObservation] = []
    executions = _executions(events)

    @asynccontextmanager
    async def access() -> AsyncGenerator[None]:
        raise RuntimeError("workspace unavailable")
        yield

    async def work() -> object:
        pytest.fail("the tool must not run when access fails")

    task = executions.submit("edit", "apply_patch", work, access=access())
    with pytest.raises(ValueError, match="already used"):
        executions.submit("edit", "other", work)
    with pytest.raises(RuntimeError, match="workspace unavailable"):
        await task
    assert await executions.wait(["edit"], None) == [
        {"execution_id": "edit", "tool": "apply_patch", "status": "failed"}
    ]
    assert events == [ToolError("apply_patch", "workspace unavailable", "edit")]
