from sqlalchemy.engine import Connection

# Keep the existing activity cursor and project updates in the same commit as their source.
_TRIGGERS = (
    """
CREATE TRIGGER IF NOT EXISTS session_activity_updated AFTER INSERT ON run_events
BEGIN
    UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
    WHERE id = (SELECT session_id FROM runs WHERE id = NEW.run_id);
END;""",
    """CREATE TRIGGER IF NOT EXISTS session_metadata_updated
AFTER UPDATE OF title, session_policy ON sessions
WHEN NEW.title != OLD.title OR NEW.session_policy != OLD.session_policy
BEGIN
    UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
    WHERE id = NEW.id;
END;""",
    """CREATE TRIGGER IF NOT EXISTS activity_run_queued AFTER INSERT ON runs
WHEN NEW.status = 'queued'
BEGIN
    INSERT INTO run_events (run_id, kind, text)
    VALUES (NEW.id, 'queued', 'Instruction queued.');
END;""",
    """CREATE TRIGGER IF NOT EXISTS activity_run_transition AFTER UPDATE OF status ON runs
WHEN NEW.status != OLD.status
BEGIN
    INSERT INTO run_events (run_id, kind, text)
    VALUES (
        NEW.id,
        CASE NEW.status WHEN 'running' THEN 'started' ELSE NEW.status END,
        CASE NEW.status
            WHEN 'running' THEN 'Run started.'
            WHEN 'stopping' THEN 'Stop requested.'
            WHEN 'stopped' THEN 'Run stopped. Workspace changes were kept.'
            ELSE COALESCE(NEW.outcome_text, '')
        END
    );
END;""",
    """CREATE TRIGGER IF NOT EXISTS activity_instruction_assigned AFTER INSERT ON run_follow_ups
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail)
    VALUES (NEW.run_id, 'follow_up_accepted', '', NEW.instruction_id);
END;""",
    """CREATE TRIGGER IF NOT EXISTS activity_instruction_delivered AFTER UPDATE OF delivered ON run_follow_ups
WHEN OLD.delivered = 0 AND NEW.delivered = 1
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail)
    VALUES (NEW.run_id, 'follow_up_delivered', '', NEW.instruction_id);
END;""",
    """CREATE TRIGGER IF NOT EXISTS activity_publication_recorded AFTER INSERT ON run_publications
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail, repository)
    VALUES (
        NEW.run_id,
        CASE NEW.action WHEN 'pull_request' THEN 'pull_request' ELSE 'pushed' END,
        COALESCE(NEW.pull_request_url, NEW.commit_sha),
        NEW.title,
        NEW.repository
    );
END;""",
)


def create_activity_projection(connection: Connection) -> None:
    # SQLite triggers have no Alembic operation. Execute them individually so
    # the baseline DDL and revision stamp are not implicitly committed.
    for trigger in _TRIGGERS:
        connection.exec_driver_sql(trigger)
