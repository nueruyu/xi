import asyncio

import pytest
from agent import AgentObserver, GenerationPreview, current_tool_execution
from agent._tools import ToolExecutionControls, ToolExecutionManager
from agent._tools._execution import ToolExecution
from agent.events import (
    AgentEvent,
    ToolExecutionFinished,
    ToolExecutionProgress,
    ToolExecutionQueued,
    ToolExecutionStarted,
)
from agent.exceptions import AgentCleanupError, AgentObservationError, ToolError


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
                    await manager.wait_first([], invalid)
            await manager.wait_first([one, two], 0.001)
            assert all(e.pending for e in manager.list_executions())
            selected = asyncio.create_task(manager.wait_first([one], None))
            next_completion = asyncio.create_task(manager.wait_first([two, one], None))
            fast.set()
            await next_completion
            assert manager.get(two).state == "completed" and not selected.done()
            slow.set()
            await selected
            assert manager.get(one).state == "completed"
            assert await manager.result(one) is True
            assert await manager.result(two) is True
            with pytest.raises(ToolError):
                await manager.wait_first(["one"], 0)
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
                await first_manager.wait_first([second], 0)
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


def test_tool_execution_owns_transitions() -> None:
    queued = ToolExecution("id", "call", "shell", {})
    assert queued.pending
    with pytest.raises(ToolError):
        queued.finish("completed")
    with pytest.raises(ToolError):
        queued.report_progress({"stdout": "early"})
    running = queued.start()
    assert queued.state == "queued"
    with pytest.raises(ToolError):
        running.start()
    progressed = running.report_progress({"stdout": "running"})
    assert progressed.progress == {"stdout": "running"}
    finished = progressed.finish("completed")
    assert finished.state == "completed"
    assert not finished.pending and finished.progress is None
    with pytest.raises(ToolError):
        finished.finish("failed")
    assert queued.finish("cancelled").state == "cancelled"


async def test_control_tools_hide_their_own_executions() -> None:
    manager = ToolExecutionManager(Observer())
    controls = ToolExecutionControls(manager)
    release = asyncio.Event()

    async def block() -> bool:
        return await release.wait()

    try:
        async with asyncio.timeout(5):
            regular = await manager.submit("shell", "shell", {}, block)
            control = await manager.submit(
                "wait_tools", "wait", {}, block, control=True
            )
            assert await controls.wait_tools([regular, regular], 0) == [
                await controls.get_tool_status(regular)
            ]
            assert await controls.list_tool_executions() == [
                await controls.get_tool_status(regular)
            ]
            with pytest.raises(ToolError):
                await controls.get_tool_status(control)
            with pytest.raises(ToolError):
                await controls.wait_tools([control], 0)
            release.set()
            assert await manager.result(regular) is True
            assert await manager.result(control) is True
    finally:
        await manager.close()


async def test_progress_observation_failure_does_not_fail_tool() -> None:
    class FailingProgressObserver(Observer):
        async def on_event(self, event: AgentEvent) -> None:
            if isinstance(event, ToolExecutionProgress):
                raise RuntimeError("progress sink unavailable")
            await super().on_event(event)

    observer = FailingProgressObserver()
    manager = ToolExecutionManager(observer)
    reported, release = asyncio.Event(), asyncio.Event()

    async def action() -> str:
        await current_tool_execution().report_progress({"stdout": "working"})
        reported.set()
        await release.wait()
        return "completed once"

    try:
        async with asyncio.timeout(5):
            execution_id = await manager.submit("shell", "call", {}, action)
            await reported.wait()
            assert manager.get(execution_id).progress == {"stdout": "working"}
            release.set()
            assert await manager.result(execution_id) == "completed once"
            assert manager.get(execution_id).state == "completed"
            assert [type(event) for event in observer.events] == [
                ToolExecutionQueued,
                ToolExecutionStarted,
                ToolExecutionFinished,
            ]
    finally:
        await manager.close()


@pytest.mark.parametrize("fail_at", ["queued", "started", "finished"])
async def test_lifecycle_observation_failure_does_not_replay_tool(
    fail_at: str,
) -> None:
    event_types = {
        "queued": ToolExecutionQueued,
        "started": ToolExecutionStarted,
        "finished": ToolExecutionFinished,
    }

    class FailingObserver(Observer):
        async def on_event(self, event: AgentEvent) -> None:
            if isinstance(event, event_types[fail_at]):
                raise RuntimeError("recording unavailable")
            await super().on_event(event)

    calls = 0

    async def action() -> str:
        nonlocal calls
        calls += 1
        return "done"

    manager = ToolExecutionManager(FailingObserver())
    async with asyncio.timeout(5):
        with pytest.raises(AgentObservationError):
            execution_id = await manager.submit("shell", "call", {}, action)
            await manager.result(execution_id)
        with pytest.raises(AgentCleanupError):
            await manager.close()
    assert calls == (1 if fail_at == "finished" else 0)


async def test_initial_wait_budget_only_applies_to_regular_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("agent._tools._execution_manager._INITIAL_WAIT_SECONDS", 0.0)
    manager = ToolExecutionManager(Observer())
    release = asyncio.Event()
    waiting = asyncio.Event()

    async def block() -> bool:
        waiting.set()
        return await release.wait()

    try:
        async with asyncio.timeout(5):
            regular = await manager.submit("shell", "shell", {}, block)
            assert not await manager.wait_for_initial_result(regular)
            control = await manager.submit(
                "wait_tools", "wait", {}, block, control=True
            )
            waiter = asyncio.create_task(manager.wait_for_initial_result(control))
            await waiting.wait()
            await asyncio.sleep(0)
            assert not waiter.done()
            release.set()
            assert await waiter
            assert await manager.result(control) is True
            assert await manager.result(regular) is True
    finally:
        await manager.close()
