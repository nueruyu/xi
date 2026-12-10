-- DDL emitted by the original revision 0001. Keep independent of current migrations.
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
    default_https_hosts TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS instructions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (id, session_id)
);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    initial_instruction_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    outcome_text TEXT,
    summary_title TEXT,
    summary TEXT,
    FOREIGN KEY (initial_instruction_id, session_id)
        REFERENCES instructions(id, session_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS runs_by_session ON runs(session_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_executing_run_per_session ON runs(session_id)
    WHERE status IN ('running', 'stopping');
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
    patch_lines INTEGER,
    activity_id INTEGER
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

CREATE INDEX IF NOT EXISTS tool_events_by_call
    ON run_events(run_id,tool_call_id,kind) WHERE tool_call_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_call
    ON run_events(run_id,tool_call_id) WHERE tool_execution_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_execution
    ON run_events(tool_execution_id) WHERE tool_execution_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS activity_boundaries_by_run
        ON run_events(run_id, id) WHERE kind IN ('text', 'completed', 'follow_up_delivered', 'approval_requested', 'commit', 'pushed', 'pull_request', 'stopping', 'stopped', 'cancelled', 'failed', 'interrupted');

CREATE INDEX IF NOT EXISTS activity_ids_by_run
        ON run_events(run_id, activity_id DESC, id) WHERE activity_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS inference_usage (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL,
    inference_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    PRIMARY KEY (run_id, purpose, inference_id)
);

CREATE TABLE IF NOT EXISTS run_metrics (
    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    metrics TEXT NOT NULL
);

CREATE TRIGGER run_event_activity_assigned
AFTER INSERT ON run_events
WHEN NEW.kind IN ('reasoning', 'tool_call', 'tool_started', 'tool_result', 'tool_error', 'tool_cancelled', 'tool_interrupted', 'tool_progress', 'tool_reply', 'tool_rejected') AND NEW.activity_id IS NULL
BEGIN
    UPDATE run_events SET activity_id = coalesce(
        CASE WHEN run_events.kind IN ('tool_progress', 'tool_started', 'tool_result', 'tool_error', 'tool_cancelled', 'tool_interrupted') THEN (
            SELECT call.activity_id FROM run_events call
            WHERE call.run_id = run_events.run_id AND call.kind = 'tool_call'
              AND call.tool_call_id = run_events.tool_call_id AND call.text = run_events.text
              AND call.id < run_events.id
            ORDER BY call.id DESC LIMIT 1
        ) END,
        (SELECT CASE WHEN EXISTS (
            SELECT 1 FROM run_events boundary
            WHERE boundary.run_id = run_events.run_id
              AND boundary.kind IN ('text', 'completed', 'follow_up_delivered', 'approval_requested', 'commit', 'pushed', 'pull_request', 'stopping', 'stopped', 'cancelled', 'failed', 'interrupted')
              AND boundary.id > latest.id AND boundary.id < run_events.id
        ) THEN latest.activity_id + 1 ELSE latest.activity_id END
        FROM run_events latest
        WHERE latest.run_id = run_events.run_id AND latest.activity_id IS NOT NULL
          AND latest.id < run_events.id
        ORDER BY latest.activity_id DESC, latest.id LIMIT 1),
        1
    ) WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS session_activity_updated AFTER INSERT ON run_events
BEGIN
    UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
    WHERE id = (SELECT session_id FROM runs WHERE id = NEW.run_id);
END;

CREATE TRIGGER IF NOT EXISTS session_metadata_updated
AFTER UPDATE OF title, session_policy ON sessions
WHEN NEW.title != OLD.title OR NEW.session_policy != OLD.session_policy
BEGIN
    UPDATE sessions SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
    WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS activity_run_queued AFTER INSERT ON runs
WHEN NEW.status = 'queued'
BEGIN
    INSERT INTO run_events (run_id, kind, text)
    VALUES (NEW.id, 'queued', 'Instruction queued.');
END;

CREATE TRIGGER IF NOT EXISTS activity_run_transition AFTER UPDATE OF status ON runs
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
END;

CREATE TRIGGER IF NOT EXISTS activity_instruction_assigned AFTER INSERT ON run_follow_ups
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail)
    VALUES (NEW.run_id, 'follow_up_accepted', '', NEW.instruction_id);
END;

CREATE TRIGGER IF NOT EXISTS activity_instruction_delivered AFTER UPDATE OF delivered ON run_follow_ups
WHEN OLD.delivered = 0 AND NEW.delivered = 1
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail)
    VALUES (NEW.run_id, 'follow_up_delivered', '', NEW.instruction_id);
END;

CREATE TRIGGER IF NOT EXISTS activity_publication_recorded AFTER INSERT ON run_publications
BEGIN
    INSERT INTO run_events (run_id, kind, text, detail, repository)
    VALUES (
        NEW.run_id,
        CASE NEW.action WHEN 'pull_request' THEN 'pull_request' ELSE 'pushed' END,
        COALESCE(NEW.pull_request_url, NEW.commit_sha),
        NEW.title,
        NEW.repository
    );
END;
