import asyncio

import pytest
from xi_core.application.workspace import CommandOutput, CommandOutputChunk
from xi_core.infrastructure.pydantic_agent._shell_session import ShellSession


async def test_wait_reads_each_stream_once_without_restarting_the_command() -> None:
    session = ShellSession()
    release = asyncio.Event()
    wrote = asyncio.Event()
    calls = 0

    async def run(receive: CommandOutputChunk) -> CommandOutput:
        nonlocal calls
        calls += 1
        receive("stdout", b"hi\n\xe2")
        receive("stderr", b"warn")
        wrote.set()
        await release.wait()
        receive("stdout", b"\x82\xac\n")
        return CommandOutput(7, "hi\n\u20ac\n", "warning")

    initial = await session.start(run, 0, "start")
    session_id = initial["session_id"]
    assert isinstance(session_id, str)
    await wrote.wait()
    with pytest.raises(ValueError, match="previous command"):
        await session.start(run, 0, "duplicate")
    with pytest.raises(ValueError, match="Unknown"):
        await ShellSession().poll(session_id, 0, "other-run")
    partial = await session.poll(session_id, 0, "poll")
    assert str(initial["stdout"]) + str(partial["stdout"]) == "hi\n"
    assert str(initial["stderr"]) + str(partial["stderr"]) == "warn"
    assert partial["session_id"] == session_id
    release.set()
    assert await session.poll(session_id, 1000, "finish") == {
        "exit_code": 7,
        "stdout": "\u20ac\n",
        "stderr": "ing",
    }
    with pytest.raises(ValueError, match="Unknown"):
        await session.poll(session_id, 0, "finished")
    assert calls == 1


async def test_close_waits_for_outstanding_command_cleanup() -> None:
    session = ShellSession()
    started, cleaned = asyncio.Event(), asyncio.Event()

    async def run(receive: CommandOutputChunk) -> CommandOutput:
        started.set()
        try:
            await asyncio.Event().wait()
            raise AssertionError("unexpected completion")
        finally:
            await asyncio.sleep(0)
            cleaned.set()

    pending = await session.start(run, 0, "start")
    await started.wait()
    await session.close()
    assert cleaned.is_set()
    with pytest.raises(ValueError, match="Unknown"):
        await session.poll(str(pending["session_id"]), 0, "closed")
