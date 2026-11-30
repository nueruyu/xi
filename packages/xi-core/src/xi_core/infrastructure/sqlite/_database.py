import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

import aiosqlite

from ...application import TransactionScope
from ...domain.environment_policy import legacy_environment_policy
from ._activity_projection import activity_projection

_instruction_table = """
CREATE TABLE IF NOT EXISTS instructions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (id, session_id)
);
"""

_run_columns = """
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    initial_instruction_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    outcome_text TEXT,
    FOREIGN KEY (initial_instruction_id, session_id)
        REFERENCES instructions(id, session_id) ON DELETE CASCADE
"""

_schema = f"""
CREATE TABLE IF NOT EXISTS environments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    image TEXT NOT NULL,
    repositories TEXT NOT NULL,
    environment_policy TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    environment_id TEXT NOT NULL REFERENCES environments(id),
    name TEXT NOT NULL,
    image TEXT NOT NULL,
    repositories TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleting INTEGER NOT NULL DEFAULT 0,
    active_run_id TEXT REFERENCES runs(id),
    environment_policy TEXT NOT NULL DEFAULT '',
    session_policy TEXT NOT NULL DEFAULT '',
    default_https_hosts TEXT NOT NULL DEFAULT '[]'
);
{_instruction_table}
CREATE TABLE IF NOT EXISTS runs ({_run_columns});
CREATE INDEX IF NOT EXISTS runs_by_session ON runs(session_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_executing_run_per_session ON runs(session_id)
    WHERE status IN ('running', 'stopping');
DROP INDEX IF EXISTS one_running_run_per_session;
CREATE TABLE IF NOT EXISTS run_follow_ups (
    instruction_id TEXT PRIMARY KEY REFERENCES instructions(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    delivered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS run_follow_ups_pending ON run_follow_ups(run_id, delivered);
CREATE TABLE IF NOT EXISTS instruction_submissions (
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    submission_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    instruction_id TEXT NOT NULL REFERENCES instructions(id) ON DELETE CASCADE,
    PRIMARY KEY (session_id, submission_id)
);
CREATE TABLE IF NOT EXISTS run_usage (
    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    detail TEXT,
    repository TEXT,
    tool_call_id TEXT,
    tool_execution_id TEXT,
    observed_at TEXT,
    patch_lines INTEGER
);
CREATE INDEX IF NOT EXISTS run_events_by_run ON run_events(run_id, id);
CREATE INDEX IF NOT EXISTS completed_events_by_run ON run_events(run_id, id) WHERE kind = 'completed';
CREATE TABLE IF NOT EXISTS run_publications (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    repository TEXT NOT NULL,
    branch TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    pull_request_url TEXT,
    title TEXT
);
"""


# The previous workbench stored the original user input on each run.
# Preserve run IDs and event cursors; an existing run supplies its input ID once.
_move_legacy_instructions = f"""
PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;
{_instruction_table}
INSERT INTO instructions (id, session_id, prompt, created_at)
    SELECT id, session_id, prompt, created_at FROM runs;
CREATE TABLE upgraded_runs ({_run_columns});
INSERT INTO upgraded_runs (id, session_id, initial_instruction_id, status, created_at)
    SELECT id, session_id, id, status, created_at FROM runs ORDER BY rowid;
DROP TABLE runs;
ALTER TABLE upgraded_runs RENAME TO runs;
COMMIT;
PRAGMA foreign_keys = ON;
"""


_add_workspace_reservation = """
BEGIN IMMEDIATE;
ALTER TABLE sessions ADD COLUMN active_run_id TEXT REFERENCES runs(id);
UPDATE sessions SET active_run_id = (
    SELECT runs.id FROM runs
    WHERE runs.session_id = sessions.id AND runs.status IN ('running', 'stopping')
);
COMMIT;
"""


_restore_run_outcomes = """
UPDATE runs SET outcome_text = (
    SELECT text FROM run_events
    WHERE run_id = runs.id AND kind = runs.status ORDER BY id DESC LIMIT 1
) WHERE status IN ('completed', 'failed', 'interrupted') AND outcome_text IS NULL
"""

_add_run_outcome = f"""
BEGIN IMMEDIATE;
ALTER TABLE runs ADD COLUMN outcome_text TEXT;
{_restore_run_outcomes};
COMMIT;
"""


# The old mutable rows identify accepted executions. Unrelated historical model
# exchanges can have call IDs too, so only attach IDs to these tracked launches.
_move_tool_executions = """
UPDATE run_events SET tool_execution_id = lower(hex(randomblob(16)))
WHERE id IN (
    SELECT (SELECT max(e.id) FROM run_events e WHERE e.run_id = t.run_id
        AND e.tool_call_id = t.call_id AND e.kind = 'tool_call' AND e.text = t.name)
    FROM run_tool_executions t
);
INSERT INTO run_events (run_id,kind,text,tool_call_id,tool_execution_id)
SELECT t.run_id,'tool_call',t.name,t.call_id,lower(hex(randomblob(16)))
FROM run_tool_executions t
WHERE NOT EXISTS (SELECT 1 FROM run_events e WHERE e.run_id = t.run_id
    AND e.tool_call_id = t.call_id AND e.tool_execution_id IS NOT NULL)
ORDER BY t.run_id,t.position;
INSERT INTO run_events (run_id,kind,text,tool_call_id)
SELECT t.run_id,'tool_started',t.name,t.call_id FROM run_tool_executions t
WHERE t.state = 'running' AND NOT EXISTS (SELECT 1 FROM run_events e
    WHERE e.run_id = t.run_id AND e.tool_call_id = t.call_id AND e.kind = 'tool_started')
ORDER BY t.run_id,t.position;
INSERT INTO run_events (run_id,kind,text,tool_call_id)
SELECT t.run_id, CASE t.state WHEN 'completed' THEN 'tool_result'
    WHEN 'failed' THEN 'tool_error' WHEN 'cancelled' THEN 'tool_cancelled'
    WHEN 'interrupted' THEN 'tool_interrupted' END, t.name, t.call_id
FROM run_tool_executions t
WHERE t.state IN ('completed','failed','cancelled','interrupted')
    AND NOT EXISTS (SELECT 1 FROM run_events e WHERE e.run_id = t.run_id AND e.tool_call_id = t.call_id
        AND e.kind IN ('tool_result','tool_error','tool_cancelled','tool_interrupted'))
ORDER BY t.run_id,t.position;
"""

_move_tool_previews = """
INSERT INTO run_events (run_id,kind,text,detail,tool_call_id)
SELECT t.run_id,'tool_progress',t.name,t.preview,t.call_id FROM run_tool_executions t
WHERE t.state = 'running' AND t.preview IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM run_events e WHERE e.run_id = t.run_id
        AND e.tool_call_id = t.call_id AND e.kind = 'tool_progress')
ORDER BY t.run_id,t.position;
"""


class SqliteDatabase:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._transactions: dict[asyncio.Task[object], aiosqlite.Connection] = {}

    def _active_connection(self) -> aiosqlite.Connection | None:
        owner = asyncio.current_task()
        return self._transactions.get(owner) if owner is not None else None

    @asynccontextmanager
    async def _open(self) -> AsyncGenerator[aiosqlite.Connection]:
        async with aiosqlite.connect(
            self._path, isolation_level=None, timeout=10
        ) as connection:
            connection.row_factory = aiosqlite.Row
            await connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    async def initialize(self) -> None:
        self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        async with self._open() as connection:
            await connection.execute("PRAGMA journal_mode = WAL")
            columns = await connection.execute_fetchall("PRAGMA table_info(runs)")
            legacy_runs = any(column["name"] == "prompt" for column in columns)
            if legacy_runs:
                await connection.executescript(_move_legacy_instructions)
            await connection.executescript(_schema)
            event_columns = {
                row["name"]
                for row in await connection.execute_fetchall(
                    "PRAGMA table_info(run_events)"
                )
            }
            for name in ("tool_call_id", "tool_execution_id", "observed_at"):
                if name not in event_columns:
                    await connection.execute(
                        f"ALTER TABLE run_events ADD COLUMN {name} TEXT"
                    )
            if "patch_lines" not in event_columns:
                await connection.execute(
                    "ALTER TABLE run_events ADD COLUMN patch_lines INTEGER"
                )
            await connection.executescript("""
                CREATE INDEX IF NOT EXISTS tool_events_by_call
                    ON run_events(run_id,tool_call_id,kind) WHERE tool_call_id IS NOT NULL;
                DROP INDEX IF EXISTS shell_progress_by_call;
                CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_call
                    ON run_events(run_id,tool_call_id) WHERE tool_execution_id IS NOT NULL;
                CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_execution
                    ON run_events(tool_execution_id) WHERE tool_execution_id IS NOT NULL;
            """)
            tool_columns = await connection.execute_fetchall(
                "PRAGMA table_info(run_tool_executions)"
            )
            if tool_columns:
                has_preview = any(row["name"] == "preview" for row in tool_columns)
                await connection.executescript(
                    "BEGIN IMMEDIATE;\n"
                    + _move_tool_executions
                    + (_move_tool_previews if has_preview else "")
                    + "DROP TABLE run_tool_executions; COMMIT;"
                )
            await connection.execute("BEGIN IMMEDIATE")
            for table in ("environments", "sessions"):
                columns = {
                    row["name"]
                    for row in await connection.execute_fetchall(
                        f"PRAGMA table_info({table})"
                    )
                }
                if "environment_policy" not in columns:
                    await connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN environment_policy TEXT NOT NULL DEFAULT ''"
                    )
                if table == "sessions" and "session_policy" not in columns:
                    await connection.execute(
                        "ALTER TABLE sessions ADD COLUMN session_policy TEXT NOT NULL DEFAULT ''"
                    )
                if table == "sessions" and "default_https_hosts" not in columns:
                    # Legacy sessions had an explicit list and no built-in hosts.
                    await connection.execute(
                        "ALTER TABLE sessions ADD COLUMN default_https_hosts TEXT NOT NULL DEFAULT '[]'"
                    )
                if "https_hosts" in columns or "environment_policy" not in columns:
                    host_column = "https_hosts" if "https_hosts" in columns else "'[]'"
                    for row in await connection.execute_fetchall(
                        f"SELECT id, environment_policy, {host_column} AS hosts FROM {table}"
                    ):
                        text = legacy_environment_policy(
                            row["environment_policy"], json.loads(row["hosts"])
                        )
                        await connection.execute(
                            f"UPDATE {table} SET environment_policy = ? WHERE id = ?",
                            (text, row["id"]),
                        )
                    if "https_hosts" in columns:
                        await connection.execute(
                            f"ALTER TABLE {table} DROP COLUMN https_hosts"
                        )
            await connection.commit()
            instruction_columns = await connection.execute_fetchall(
                "PRAGMA table_info(instructions)"
            )
            if any(column["name"] == "publication" for column in instruction_columns):
                await connection.execute(
                    "ALTER TABLE instructions DROP COLUMN publication"
                )

            run_columns = await connection.execute_fetchall("PRAGMA table_info(runs)")
            if not any(column["name"] == "outcome_text" for column in run_columns):
                await connection.executescript(_add_run_outcome)
            elif legacy_runs:
                await connection.execute(_restore_run_outcomes)
            await connection.executescript(activity_projection)
            session_columns = await connection.execute_fetchall(
                "PRAGMA table_info(sessions)"
            )
            if not any(column["name"] == "active_run_id" for column in session_columns):
                await connection.executescript(_add_workspace_reservation)

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active_connection()
        if connection is None:
            async with self._open() as reader:
                yield reader
        else:
            yield connection

    @asynccontextmanager
    async def transaction_scope(self) -> AsyncGenerator[None]:
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("A transaction must run in an asyncio task.")
        if owner in self._transactions:
            raise RuntimeError("Transaction scopes must not overlap in the same task.")
        async with self._open() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            self._transactions[owner] = connection
            try:
                yield
            except BaseException:
                await connection.rollback()
                raise
            else:
                await connection.commit()
            finally:
                del self._transactions[owner]

    @asynccontextmanager
    async def write_connection(self) -> AsyncGenerator[aiosqlite.Connection]:
        connection = self._active_connection()
        if connection is None:
            raise RuntimeError("Database writes require a transaction scope.")
        yield connection


class SqliteTransactionScope(TransactionScope):
    def __init__(self, database: SqliteDatabase) -> None:
        self._database = database

    def __call__(self) -> AbstractAsyncContextManager[None]:
        return self._database.transaction_scope()
