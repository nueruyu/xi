from ._activity_grouping import ACTIVITY_BOUNDARY_KINDS

INSTRUCTION_TABLE = """
CREATE TABLE IF NOT EXISTS instructions (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (id, session_id)
);
"""

RUN_COLUMNS = """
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
"""

TABLES = f"""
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
    title TEXT,
    created_at TEXT NOT NULL,
    deleting INTEGER NOT NULL DEFAULT 0,
    active_run_id TEXT REFERENCES runs(id),
    environment_policy TEXT NOT NULL DEFAULT '',
    session_policy TEXT NOT NULL DEFAULT '',
    default_https_hosts TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT
);
{INSTRUCTION_TABLE}
CREATE TABLE IF NOT EXISTS runs ({RUN_COLUMNS});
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
"""

EVENT_INDEXES = """
CREATE INDEX IF NOT EXISTS tool_events_by_call
    ON run_events(run_id,tool_call_id,kind) WHERE tool_call_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_call
    ON run_events(run_id,tool_call_id) WHERE tool_execution_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tool_launch_by_execution
    ON run_events(tool_execution_id) WHERE tool_execution_id IS NOT NULL;
"""


ACTIVITY_INDEXES = (
    f"""CREATE INDEX IF NOT EXISTS activity_boundaries_by_run
        ON run_events(run_id, id) WHERE kind IN {ACTIVITY_BOUNDARY_KINDS}""",
    """CREATE INDEX IF NOT EXISTS activity_ids_by_run
        ON run_events(run_id, activity_id DESC, id) WHERE activity_id IS NOT NULL""",
)

INFERENCE_USAGE_TABLE = """
CREATE TABLE IF NOT EXISTS inference_usage (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL,
    inference_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    PRIMARY KEY (run_id, purpose, inference_id)
)
"""

RUN_METRICS_TABLE = """
CREATE TABLE IF NOT EXISTS run_metrics (
    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    metrics TEXT NOT NULL
)
"""


SESSION_SUMMARY_TABLES = (
    """CREATE TABLE IF NOT EXISTS session_summary_inputs (
           id INTEGER PRIMARY KEY,
           session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
           run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE
       )""",
    """CREATE INDEX IF NOT EXISTS session_summary_inputs_by_session
       ON session_summary_inputs(session_id, id)""",
    """CREATE TABLE IF NOT EXISTS session_summaries (
           session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
           through_input_id INTEGER NOT NULL REFERENCES session_summary_inputs(id) ON DELETE CASCADE,
           title TEXT NOT NULL,
           content TEXT NOT NULL
       )""",
)

SESSION_SUMMARY_INPUT_PROJECTION = """
CREATE TRIGGER IF NOT EXISTS session_summary_input_created
AFTER UPDATE OF summary ON runs
WHEN OLD.summary IS NULL AND NEW.summary IS NOT NULL AND NEW.summary_title IS NOT NULL
BEGIN
    INSERT INTO session_summary_inputs (session_id, run_id) VALUES (NEW.session_id, NEW.id);
END;
"""
