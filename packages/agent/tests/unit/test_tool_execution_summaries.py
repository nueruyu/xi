import asyncio
import logging

import pytest
from agent import AgentObserver
from agent._tool_execution_summaries import ToolExecutionSummaries
from agent.events import AgentEvent, ToolExecutionSummarized


class Observer(AgentObserver):
    def __init__(self) -> None:
        self.events: list[AgentEvent] = []
        self.fail = False

    async def on_event(self, event: AgentEvent) -> None:
        await asyncio.sleep(0)
        if self.fail:
            raise RuntimeError("Unavailable")
        self.events.append(event)


async def test_summary_is_optional_atomic_and_recorded_only_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="agent._tool_execution_summaries")
    observer = Observer()
    summaries = ToolExecutionSummaries(observer, run_id="run")
    summary = ToolExecutionSummarized(
        "execution", "call", "shell", "finding", 100, 20, {"exit_code": 0}
    )
    assert not await summaries.record(summary)
    summaries.mark_delivered("execution")
    assert not await summaries.record(
        ToolExecutionSummarized("execution", "call", "shell", "large", 10, 20, {})
    )
    assert not await summaries.record(
        ToolExecutionSummarized("execution", "call", "shell", " ", 100, 20, {})
    )
    observer.fail = True
    assert not await summaries.record(summary)
    assert summaries.eligible("execution")
    observer.fail = False
    results = await asyncio.gather(summaries.record(summary), summaries.record(summary))
    assert sorted(results) == [False, True]
    assert observer.events == [summary]
    assert not summaries.eligible("execution")
    messages = [record.getMessage() for record in caplog.records]
    for reason in (
        "not_delivered",
        "non_reducing_summary",
        "blank_summary",
        "recording_failed",
        "already_summarized",
    ):
        assert any(
            f"run_id=run execution_id=execution reason={reason}" in message
            for message in messages
        )
    assert (
        sum(
            "tool_summary.accepted run_id=run execution_id=execution" in message
            for message in messages
        )
        == 1
    )
