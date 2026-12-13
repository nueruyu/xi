import base64
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from persistent_storage import StorageLimits
from xi.application.history import HistoryPage, ReadRunHistory, SearchHistory
from xi.application.run import (
    AgentInference,
    AgentText,
    RunObservation,
    ToolCall,
    ToolExecutionSummarized,
    ToolFinished,
)
from xi.application.tool_execution import ReadToolOutput
from xi.domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentSpec,
    RepositorySource,
)
from xi.domain.environment_config import WebResearchPolicy
from xi.domain.run import Instruction, InstructionId, Run, RunId
from xi.domain.session import Session, SessionId
from xi.domain.tool_execution import ToolExecutionId, ToolExecutionSummary
from xi.infrastructure.agent_context._history import history_records
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteEnvironmentRepository,
    SqliteHistoryRecorder,
    SqliteRunHistory,
    SqliteRunHistoryQueryService,
    SqliteRunRepository,
    SqliteSessionRepository,
    SqliteToolExecutionRepository,
    record_observation,
)
from xi.infrastructure.tool_output import FileToolOutputStore
from xi.infrastructure.xic import XicRequestHandler

_SESSION = SessionId("session")
_OTHER_SESSION = SessionId("other")
_OLD = RunId("old")
_CURRENT = RunId("current")
_OTHER = RunId("foreign")
_EXECUTION = ToolExecutionId("execution")
_LIMITS = StorageLimits(4 << 20, 8 << 20, 16 << 20, 0, 20)


class HistoryFixture:
    def __init__(self, path: Path) -> None:
        self.db = SqliteDatabase(path / "state.sqlite3")
        self.runs = SqliteRunRepository(self.db)
        self.history = SqliteHistoryRecorder(self.db)
        self.outputs = FileToolOutputStore(path / "outputs", _LIMITS)
        self.queries = SqliteRunHistoryQueryService(
            SqliteRunHistory(self.db, self.outputs)
        )
        self.read = ReadRunHistory(self.runs, self.queries)
        self.search = SearchHistory(self.runs, self.queries)

    async def add_run(self, session: SessionId, run_id: RunId, prompt: str) -> None:
        async with self.db.transaction_scope():
            await self.runs.add(
                Run.queue(
                    run_id,
                    session,
                    Instruction(InstructionId(run_id.value), prompt, "now"),
                )
            )
            await self.history.record(run_id, "queued", "Instruction queued.")

    async def observe(
        self,
        run_id: RunId,
        *events: AgentInference
        | AgentText
        | ToolCall
        | ToolFinished
        | ToolExecutionSummarized,
    ) -> None:
        async with self.db.transaction_scope():
            for event in events:
                await record_observation(self.db, RunObservation(run_id, event))

    async def initialize(self) -> None:
        await self.db.initialize()
        spec = EnvironmentSpec("Test", "python:3.11", (RepositorySource("test/repo"),))
        environment = Environment(EnvironmentId("env"), spec)
        async with self.db.transaction_scope():
            await SqliteEnvironmentRepository(self.db).save(environment)
            for session_id in (_SESSION, _OTHER_SESSION):
                await SqliteSessionRepository(self.db).add(
                    Session(session_id, environment.id, spec, "Test", "now")
                )
        await self.add_run(_SESSION, _OLD, "earlier instruction: needle")
        await self.add_run(_SESSION, _CURRENT, "current instruction: needle")
        await self.add_run(_OTHER_SESSION, _OTHER, "foreign secret: needle")

    async def search_all(
        self,
        query: str,
        run: str | None = None,
        tool: str | None = None,
        kind: str | None = None,
    ) -> list[HistoryPage]:
        pages: list[HistoryPage] = []
        cursor = None
        for _ in range(100):
            page = await self.search.execute(
                _CURRENT, query, run, tool, kind, cursor, 2
            )
            pages.append(page)
            if page.next_cursor is None:
                return pages
            assert page.next_cursor != cursor
            cursor = page.next_cursor
        raise AssertionError("History search did not finish.")


@pytest.fixture
async def history(tmp_path: Path) -> HistoryFixture:
    fixture = HistoryFixture(tmp_path)
    await fixture.initialize()
    return fixture


async def test_read_pages_preserve_utf8_and_instruction_sources(
    history: HistoryFixture,
) -> None:
    message = "prefix " + "\u65e5\U0001f600" * 1800 + "\x00 end"
    await history.observe(_OLD, AgentText(message))
    # The original instruction is not dependent on the queued event projection.
    async with history.db.transaction_scope():
        async with history.db.write_connection() as connection:
            await connection.exec_driver_sql(
                "DELETE FROM run_events WHERE run_id = ? AND kind = 'queued'",
                (_OLD.value,),
            )
    cursor = None
    slices: list[str] = []
    offsets: list[int] = []
    for _ in range(100):
        page = await history.read.execute(_CURRENT, _OLD.value, cursor, 2)
        for entry in page.entries:
            assert entry.run_id == _OLD.value
            if entry.kind == "instruction":
                assert entry.text == "earlier instruction: needle"
                assert entry.reference == "i:old"
            if entry.kind == "text":
                offsets.append(entry.offset)
                slices.append(entry.text)
                assert entry.total_bytes == len(message.encode())
        if page.next_cursor is None:
            break
        assert page.next_cursor != cursor
        cursor = page.next_cursor
    else:
        raise AssertionError("History read did not finish.")
    assert "".join(slices) == message
    assert offsets == [
        len("".join(slices[:index]).encode()) for index in range(len(slices))
    ]


async def test_search_matches_are_scoped_filterable_and_retrievable(
    history: HistoryFixture,
) -> None:
    await history.observe(
        _OLD,
        AgentText("needle needle"),
        ToolCall("shell", "needle in arguments", "call", _EXECUTION),
        ToolFinished("call", "shell", "completed", "needle in result"),
    )
    pages = await history.search_all("needle")
    entries = [entry for page in pages for entry in page.entries]
    assert {entry.run_id for entry in entries} == {"old", "current"}
    assert len(entries) == 6
    assert [entry.offset for entry in entries if entry.kind == "text"] == [0, 7]
    assert sum(page.unavailable_outputs for page in pages) == 2

    pages = await history.search_all("needle", _OLD.value, "shell", "tool_call")
    [match] = [entry for page in pages for entry in page.entries]
    assert match.execution_id == _EXECUTION.value and match.field == "detail"
    page = await history.read.execute(_CURRENT, match.run_id, match.cursor, 1)
    assert page.entries[0].text == "needle in arguments"

    with pytest.raises(ValueError, match="Run not found in this session"):
        await history.read.execute(_CURRENT, _OTHER.value, None, 5)
    with pytest.raises(ValueError, match="Run not found in this session"):
        await history.search.execute(
            _CURRENT, "needle", _OTHER.value, None, None, None, 5
        )
    with pytest.raises(ValueError, match="Invalid history cursor"):
        await history.read.execute(_CURRENT, _OLD.value, "invalid", 5)
    with pytest.raises(ValueError, match="History cursor does not refer to this run"):
        await history.read.execute(_CURRENT, _CURRENT.value, match.cursor, 5)


async def test_search_scans_saved_output_beyond_excerpts_and_scan_boundaries(
    history: HistoryFixture,
) -> None:
    needle = b"\nunique-needle\n"
    payload = b"x" * ((1 << 20) - 6) + needle + b"z" * 4096
    async with history.outputs.capture(_SESSION, _EXECUTION) as capture:
        await capture.receive("stdout", payload)
        await capture.receive("stderr", b"warning unique-needle\xff")
    await history.observe(
        _OLD,
        ToolCall("shell", "build", "call", _EXECUTION),
        ToolFinished("call", "shell", "completed", "excerpt only"),
    )
    pages = await history.search_all("unique-needle", _OLD.value, "shell")
    assert any(not page.entries and page.next_cursor for page in pages)
    entries = [entry for page in pages for entry in page.entries]
    assert [entry.field for entry in entries] == ["stdout", "stderr"]
    assert [entry.offset for entry in entries] == [
        payload.index(b"unique-needle"),
        len(b"warning "),
    ]
    assert all(entry.execution_id == _EXECUTION.value for entry in entries)
    assert all(page.unavailable_outputs == 0 for page in pages)
    read = ReadToolOutput(history.outputs, history.runs)
    result = await read.execute(
        _CURRENT, _EXECUTION.value, "stdout", entries[0].offset, len(b"unique-needle")
    )
    assert result.data == b"unique-needle"


async def test_search_snapshot_does_not_include_later_records(
    history: HistoryFixture,
) -> None:
    await history.observe(_OLD, AgentText("needle needle"))
    first = await history.search.execute(_CURRENT, "needle", None, None, None, None, 1)
    assert first.next_cursor is not None
    await history.observe(_CURRENT, AgentText("new needle"))
    cursor = first.next_cursor
    while cursor is not None:
        page = await history.search.execute(
            _CURRENT, "needle", None, None, None, cursor, 2
        )
        assert all("new needle" not in entry.text for entry in page.entries)
        cursor = page.next_cursor


async def test_xic_history_commands_are_repository_independent_and_bounded(
    history: HistoryFixture,
) -> None:
    await history.observe(_OLD, AgentText("\u65e5" * 6000))
    xic = XicRequestHandler(
        _CURRENT,
        WebResearchPolicy("disabled"),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        read_history=history.read,
        search_history=history.search,
    )
    assert "history-read" in await xic.execute(["--help"], "", None)
    response = await xic.execute(
        ["history-read", "--run", _OLD.value, "--limit", "20"], "", None
    )
    assert len(json.dumps(response + "\n")) <= 3800
    assert json.loads(response)["next_cursor"] is not None
    result = await xic.execute(
        ["history-search", "needle", "--run", _OLD.value], "", None
    )
    assert "earlier instruction" in result
    assert "foreign secret" not in result
    with pytest.raises(ValueError, match="History limit"):
        await xic.execute(
            ["history-read", "--run", _OLD.value, "--limit", "0"], "", None
        )


async def test_tool_summary_keeps_original_history(history: HistoryFixture) -> None:
    await history.observe(
        _OLD,
        ToolCall("shell", "build", "call", _EXECUTION),
        ToolFinished("call", "shell", "completed", "original diagnostic"),
        ToolExecutionSummarized(
            _EXECUTION,
            "call",
            "shell",
            ToolExecutionSummary("finding", 100, 20, {"exit_code": 0}),
        ),
    )
    records = SqliteRunHistory(history.db, history.outputs)
    entries = [entry async for entry in records.records(_SESSION, _OLD)]
    assert any(
        entry.kind == "tool_result" and entry.text == "original diagnostic"
        for entry in entries
    )
    assert any(
        entry.kind == "tool_execution_summarized"
        and entry.execution_id == _EXECUTION.value
        and "finding" in entry.text
        for entry in entries
    )
    compact = [
        entry
        async for entry in records.records(_SESSION, _OLD, prefer_tool_summaries=True)
    ]
    assert not any(
        entry.kind in {"tool_call", "tool_result"} and entry.field == "detail"
        for entry in compact
    )
    assert any(entry.kind == "tool_call" and entry.text == "build" for entry in entries)
    execution = await SqliteToolExecutionRepository(history.db).get(_OLD, "call")
    assert execution is not None and execution.summary is not None
    assert execution.arguments == "build" and execution.result == "original diagnostic"
    assert execution.summary.content == "finding"
    async with history.db.connection() as connection:
        marker = await connection.exec_driver_sql(
            "SELECT detail FROM run_events WHERE kind='tool_execution_summarized'"
        )
        assert marker.scalar_one() == _EXECUTION.value
    assert any(
        entry.kind == "tool_execution_summarized" and "finding" in entry.text
        for entry in compact
    )
    assert any(entry.kind == "tool_result" for entry in compact)


@pytest.mark.parametrize("base64_encoded", [True, False])
async def test_output_read_pages_fit_the_shell_without_losing_ascii_bytes(
    history: HistoryFixture, base64_encoded: bool
) -> None:
    original = b"line of data\n" * 3000
    async with history.outputs.capture(_SESSION, _EXECUTION) as capture:
        await capture.receive("stdout", original)
    handler = XicRequestHandler(
        _CURRENT,
        WebResearchPolicy("disabled"),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        read_output=ReadToolOutput(history.outputs, history.runs),
    )
    offset = 0
    while offset < len(original):
        args = ["output-read", _EXECUTION.value, "--offset", str(offset)]
        if base64_encoded:
            args.append("--base64")
        page = await handler.execute(args, "", None)
        assert len(json.dumps(page + "\n")) <= 16 * 1024
        header, body = page.split("\n", 1)
        data = base64.b64decode(body) if base64_encoded else body.encode()
        assert data and original[offset : offset + len(data)] == data
        end = offset + len(data)
        assert header == f"Bytes {offset}:{end} of {len(original)} saved bytes."
        offset = end


async def test_context_excludes_request_lifecycle_but_raw_history_retains_it(
    history: HistoryFixture,
) -> None:
    await history.observe(
        _CURRENT,
        AgentInference("started"),
        AgentText("Answer"),
        AgentInference("completed"),
    )
    records = SqliteRunHistory(history.db, history.outputs)
    raw = [entry.kind async for entry in records.records(_SESSION, _CURRENT)]
    context = [
        json.loads(record)["kind"]
        async for record in history_records(records, _SESSION, _CURRENT)
    ]
    assert raw == [
        "instruction",
        "queued",
        "inference_started",
        "text",
        "inference_finished",
    ]
    assert context == ["instruction", "queued", "text"]
