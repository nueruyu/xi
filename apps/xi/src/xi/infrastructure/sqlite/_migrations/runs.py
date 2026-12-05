from aiosqlite import Connection

from .._schema import INSTRUCTION_TABLE, RUN_COLUMNS
from ._columns import column_names

# The previous workbench stored the original user input on each run.
# Preserve run IDs and event cursors; an existing run supplies its input ID once.
_move_legacy_instructions = f"""
PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;
{INSTRUCTION_TABLE}
INSERT INTO instructions (id, session_id, prompt, created_at)
    SELECT id, session_id, prompt, created_at FROM runs;
CREATE TABLE upgraded_runs ({RUN_COLUMNS});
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


async def migrate_run_instructions(connection: Connection) -> bool:
    if "prompt" not in await column_names(connection, "runs"):
        return False
    await connection.executescript(_move_legacy_instructions)
    return True


async def migrate_run_history(
    connection: Connection, *, moved_instructions: bool
) -> None:
    if "publication" in await column_names(connection, "instructions"):
        await connection.execute("ALTER TABLE instructions DROP COLUMN publication")
    if "outcome_text" not in await column_names(connection, "runs"):
        await connection.executescript(_add_run_outcome)
    elif moved_instructions:
        await connection.execute(_restore_run_outcomes)
    if "active_run_id" not in await column_names(connection, "sessions"):
        await connection.executescript(_add_workspace_reservation)
