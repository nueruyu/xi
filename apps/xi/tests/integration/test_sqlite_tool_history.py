import sqlite3
from pathlib import Path

import pytest
from xi.application.run import AgentReasoning, RunObservation, ToolCall, ToolFinished
from xi.domain.exceptions import ConflictError
from xi.domain.run import RunId
from xi.domain.tool_execution import ToolExecutionId
from xi.infrastructure.sqlite import (
    SqliteDatabase,
    SqliteRunQueryService,
    record_observation,
)


@pytest.mark.parametrize("stored_preview", [False, True])
async def test_legacy_tool_history_survives_upgrade(
    tmp_path: Path, stored_preview: bool
) -> None:
    path = tmp_path / "workbench.sqlite3"
    db = SqliteDatabase(path)
    await db.initialize()
    with sqlite3.connect(path) as old:
        old.executescript("""
            DROP TABLE alembic_version;
            INSERT INTO environments(id,name,image,repositories) VALUES ('env','Env','python','[]');
            INSERT INTO sessions(id,environment_id,name,image,repositories,title,created_at)
                VALUES ('session','env','Env','python','[]','Test','now');
            INSERT INTO instructions VALUES ('initial','session','Test','now');
            INSERT INTO runs(id,session_id,initial_instruction_id,status,created_at)
                VALUES ('run','session','initial','running','now');
            DROP TABLE run_events;
            CREATE TABLE run_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                kind TEXT NOT NULL, text TEXT NOT NULL, detail TEXT,
                repository TEXT, tool_call_id TEXT, observed_at TEXT, patch_lines INTEGER
            );
            CREATE TABLE run_tool_executions (
                run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                call_id TEXT NOT NULL, name TEXT NOT NULL, access TEXT NOT NULL,
                position INTEGER NOT NULL, state TEXT NOT NULL, PRIMARY KEY(run_id,call_id)
            );
            INSERT INTO run_tool_executions VALUES
                ('run','done','shell','exclusive_workspace',0,'completed'),
                ('run','live','shell','exclusive_workspace',1,'running'),
                ('run','other','read','independent',2,'running'),
                ('run','queued','write','exclusive_workspace',3,'queued'),
                ('run','failed','search','independent',4,'failed');
            INSERT INTO run_events (id,run_id,kind,text,detail,tool_call_id) VALUES
                (10,'run','tool_call','shell','args','done'),
                (11,'run','tool_result','shell','original output','done'),
                (12,'run','tool_call','shell','args','live'),
                (13,'run','tool_progress','shell','{"stdout":"latest"}','live'),
                (14,'run','tool_call','wait','old arguments','untracked');
        """)
        if stored_preview:
            old.executescript("""
                ALTER TABLE run_tool_executions ADD COLUMN preview TEXT;
                UPDATE run_tool_executions SET preview='{"stdout":"snapshot"}';
            """)

    run_id = RunId("run")
    queries = SqliteRunQueryService(db)
    await db.initialize()
    calls = await queries.tool_calls(run_id)
    await db.initialize()
    assert calls == await queries.tool_calls(run_id)
    assert [c.call_id for c in calls] == ["done", "live", "other", "queued", "failed"]
    assert len({c.execution_id for c in calls}) == len(calls)
    assert await queries.unfinished_tool_calls(run_id) == calls[1:4]
    assert await queries.tool_calls(run_id, [calls[2].execution_id]) == [calls[2]]
    assert await queries.tool_calls(run_id, call_id="other") == [calls[2]]
    assert await queries.tool_calls(run_id, []) == []

    with sqlite3.connect(path) as upgraded:
        assert not upgraded.execute("PRAGMA table_info(run_tool_executions)").fetchall()
        assert upgraded.execute("""
            SELECT id,kind,detail FROM run_events WHERE id BETWEEN 10 AND 14 ORDER BY id
        """).fetchall() == [
            (10, "tool_call", "args"),
            (11, "tool_result", "original output"),
            (12, "tool_call", "args"),
            (13, "tool_progress", '{"stdout":"latest"}'),
            (14, "tool_call", "old arguments"),
        ]
        previews = upgraded.execute("""
            SELECT tool_call_id,detail FROM run_events WHERE kind='tool_progress' ORDER BY id
        """).fetchall()
        assert previews == [
            ("live", '{"stdout":"latest"}'),
            *([("other", '{"stdout":"snapshot"}')] if stored_preview else []),
        ]
        assert upgraded.execute("PRAGMA foreign_key_check").fetchall() == []

    with pytest.raises(ConflictError, match="already"):
        async with db.transaction_scope():
            await record_observation(
                db,
                RunObservation(
                    run_id, ToolCall("read", "{}", "done", ToolExecutionId("new"))
                ),
            )
    assert calls == await queries.tool_calls(run_id)


async def test_activity_ids_are_backfilled_once_and_persisted(tmp_path: Path) -> None:
    path = tmp_path / "workbench.sqlite3"
    db = SqliteDatabase(path)
    await db.initialize()
    with sqlite3.connect(path) as old:
        old.executescript("""
            DROP TABLE alembic_version;
            INSERT INTO environments(id,name,image,repositories) VALUES ('env','Env','python','[]');
            INSERT INTO sessions(id,environment_id,name,image,repositories,title,created_at)
                VALUES ('session','env','Env','python','[]','Test','now');
            INSERT INTO instructions VALUES ('initial','session','Test','now'), ('second','session','Next','now');
            INSERT INTO runs(id,session_id,initial_instruction_id,status,created_at) VALUES
                ('run','session','initial','completed','now'),
                ('other','session','second','completed','now');
            DROP TRIGGER IF EXISTS run_event_activity_assigned;
            DROP INDEX activity_ids_by_run;
            ALTER TABLE run_events DROP COLUMN activity_id;
            INSERT INTO run_events (id,run_id,kind,text,tool_call_id) VALUES
                (10,'run','tool_call','shell','first'),
                (11,'run','follow_up_accepted','',NULL),
                (12,'other','reasoning','Other run',NULL),
                (13,'run','reasoning','Same group',NULL),
                (14,'run','follow_up_delivered','',NULL),
                (15,'run','text','No empty group',NULL),
                (16,'run','tool_result','shell','first'),
                (17,'run','reasoning','Next group',NULL),
                (18,'other','tool_call','shell','first'),
                (19,'run','tool_call','shell','next'),
                (20,'run','text','Report',NULL);
        """)

    expected = [
        (10, 1),
        (11, None),
        (12, 1),
        (13, 1),
        (14, None),
        (15, None),
        (16, 1),
        (17, 2),
        (18, 1),
        (19, 2),
        (20, None),
    ]
    for _ in range(2):
        await db.initialize()
        with sqlite3.connect(path) as upgraded:
            assert (
                upgraded.execute(
                    "SELECT id, activity_id FROM run_events WHERE id >= 10 ORDER BY id"
                ).fetchall()
                == expected
            )

    async with db.transaction_scope():
        for run_id, event in (
            (RunId("run"), ToolFinished("next", "shell", "completed", "Done")),
            (RunId("run"), AgentReasoning("Third group")),
            (RunId("other"), ToolFinished("first", "shell", "completed", "Done")),
        ):
            await record_observation(db, RunObservation(run_id, event))
    with sqlite3.connect(path) as upgraded:
        assert upgraded.execute(
            "SELECT id, activity_id FROM run_events WHERE id >= 21 ORDER BY id"
        ).fetchall() == [(21, 2), (22, 3), (23, 1)]
