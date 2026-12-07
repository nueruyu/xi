import asyncio

import pytest
from agent import AgentObserver, GenerationPreview, current_tool_execution
from agent._tools import ToolExecutionManager
from agent.events import (
    AgentEvent,
    ToolExecutionFinished,
    ToolExecutionProgress,
    ToolExecutionQueued,
)
from agent.exceptions import ToolError


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []

    async def on_event(self, event: AgentEvent) -> None:
        self.events.append(event)

    def on_preview(self, preview: GenerationPreview | None) -> None:
        pass


async def test_wait_for_any_selected_execution() -> None:
    observer = Observer()
    manager = ToolExecutionManager(observer)
    slow, fast = asyncio.Event(), asyncio.Event()
    entered: dict[asyncio.Event, str] = {}
    both_entered = asyncio.Event()

    async def wait(event: asyncio.Event) -> bool:
        entered[event] = current_tool_execution().execution_id
        if len(entered) == 2:
            both_entered.set()
        return await event.wait()

    try:
        async with asyncio.timeout(5):
            one = await manager.submit("read_file", "one", {}, lambda: wait(slow))
            two = await manager.submit("search", "two", {}, lambda: wait(fast))
            assert len({one, two, "one", "two"}) == 4
            await both_entered.wait()
            assert entered == {slow: one, fast: two}
            assert [e.id for e in manager.list_executions()] == [one, two]
            for invalid in (-1.0, float("inf"), float("nan")):
                with pytest.raises(ToolError, match="finite and nonnegative"):
                    await manager.wait([], invalid)
            await manager.wait([one, two], 0.001)
            assert all(e.pending for e in manager.list_executions())
            selected = asyncio.create_task(manager.wait([one], None))
            next_completion = asyncio.create_task(manager.wait([two, one], None))
            fast.set()
            await next_completion
            assert manager.get(two).state == "completed" and not selected.done()
            slow.set()
            await selected
            assert manager.get(one).state == "completed"
            assert await manager.result(one) is True
            assert await manager.result(two) is True
            with pytest.raises(ToolError):
                await manager.wait(["one"], 0)
    finally:
        await manager.close()


async def test_stop_is_scoped_to_its_agent_run() -> None:
    observer, other_observer = Observer(), Observer()
    first_manager = ToolExecutionManager(observer)
    other_manager = ToolExecutionManager(other_observer)
    entered, other_entered, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def block() -> None:
        entered.set()
        await asyncio.Event().wait()

    async def other() -> str:
        other_entered.set()
        await release.wait()
        return "other run finished"

    try:
        async with asyncio.timeout(5):
            first = await first_manager.submit("shell", "shared", {}, block)
            second = await other_manager.submit("shell", "shared", {}, other)
            await entered.wait()
            await other_entered.wait()
            assert first != second
            with pytest.raises(ToolError):
                await first_manager.wait([second], 0)
            with pytest.raises(ToolError, match="already used"):
                await first_manager.submit("shell", "shared", {}, block)
            await first_manager.close()
            assert first_manager.get(first).state == "cancelled"
            with pytest.raises(ToolError, match="not accepting"):
                await first_manager.submit("shell", "late", {}, block)
            assert other_manager.get(second).state == "running"
            release.set()
            assert await other_manager.result(second) == "other run finished"
    finally:
        await first_manager.close()
        await other_manager.close()


async def test_result_waiter_cancellation_preserves_execution_and_progress() -> None:
    observer = Observer()
    manager = ToolExecutionManager(observer)
    started, release = asyncio.Event(), asyncio.Event()

    async def action() -> str:
        context = current_tool_execution()
        await context.report_progress({"stdout": "first"})
        await context.report_progress({"stdout": "latest", "stderr": ""})
        started.set()
        await release.wait()
        return "finished once"

    try:
        async with asyncio.timeout(5):
            slow = await manager.submit("shell", "slow", {}, action)
            await started.wait()
            waiter = asyncio.create_task(manager.result(slow))
            await asyncio.sleep(0)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            running = manager.get(slow)
            assert running.state == "running"
            assert running.progress == {"stdout": "latest", "stderr": ""}
            release.set()
            assert await manager.result(slow) == "finished once"
            with pytest.raises(ToolError):
                await manager.result(slow)
            with pytest.raises(ToolError):
                await manager.report_progress(slow, {"stdout": "late"})
            assert manager.get(slow).state == "completed"
            assert manager.get(slow).progress is None
            assert sum(isinstance(e, ToolExecutionQueued) for e in observer.events) == 1
            assert (
                sum(isinstance(e, ToolExecutionProgress) for e in observer.events) == 2
            )
            assert [
                e.outcome
                for e in observer.events
                if isinstance(e, ToolExecutionFinished)
            ] == ["completed"]
    finally:
        await manager.close()
