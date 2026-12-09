from aiosqlite import Connection

from ._columns import column_names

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


async def migrate_run_events(connection: Connection) -> None:
    columns = await column_names(connection, "run_events")
    for name, kind in (
        ("tool_call_id", "TEXT"),
        ("tool_execution_id", "TEXT"),
        ("observed_at", "TEXT"),
        ("patch_lines", "INTEGER"),
    ):
        if name not in columns:
            await connection.execute(f"ALTER TABLE run_events ADD COLUMN {name} {kind}")
    await connection.execute("DROP INDEX IF EXISTS shell_progress_by_call")
    tool_columns = await column_names(connection, "run_tool_executions")
    if tool_columns:
        previews = _move_tool_previews if "preview" in tool_columns else ""
        await connection.executescript(
            "BEGIN IMMEDIATE;\n"
            + _move_tool_executions
            + previews
            + "DROP TABLE run_tool_executions; COMMIT;"
        )
