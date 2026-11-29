import asyncio

import pytest
from xi_core.application.run import ToolExecutions


async def test_wait_for_selected_or_next_execution_without_repeating_work() -> None:
    executions = ToolExecutions()
    first, second = asyncio.Event(), asyncio.Event()
    one, _ = executions.start("one", "read_file", first.wait)
    two, _ = executions.start("two", "web_search", second.wait)
    assert await executions.wait(None, 0) == [one.status(), two.status()]

    selected = asyncio.create_task(executions.wait(["one", "one"], None))
    next_completion = asyncio.create_task(executions.wait(None, None))
    await asyncio.sleep(0)
    second.set()
    async with asyncio.timeout(1):
        assert await next_completion == [one.status(), two.status()]
        assert two.state == "completed" and not selected.done()
        first.set()
        assert await selected == [one.status()]
    assert one.state == "completed"
    assert await executions.wait(None, None) == []
    with pytest.raises(ValueError, match="Unknown"):
        await ToolExecutions().wait(["one"], 0)


async def test_close_cancels_queued_and_active_work_and_retains_failure_state() -> None:
    executions = ToolExecutions()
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

    first, _ = executions.start("one", "active", active)
    failed, task = executions.start("two", "fail", fail)
    with pytest.raises(RuntimeError, match="tool failed"):
        await task
    await started.wait()
    queued, _ = executions.start("three", "queued", asyncio.Event().wait)
    await executions.close()
    assert stopped.is_set()
    assert first.state == queued.state == "cancelled"
    assert failed.state == "failed"
    assert await executions.wait(["three"], None) == [queued.status()]
