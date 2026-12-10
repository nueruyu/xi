-- Unversioned workbench with prompts on runs and tools stored separately.
CREATE TABLE environments (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, image TEXT NOT NULL,
    repositories TEXT NOT NULL
);
CREATE TABLE sessions (
    id TEXT PRIMARY KEY, environment_id TEXT NOT NULL REFERENCES environments(id),
    name TEXT NOT NULL, image TEXT NOT NULL, repositories TEXT NOT NULL,
    title TEXT NOT NULL, created_at TEXT NOT NULL, deleting INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE runs (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, text TEXT NOT NULL, detail TEXT, repository TEXT
);
CREATE TABLE run_tool_executions (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    call_id TEXT NOT NULL, name TEXT NOT NULL, state TEXT NOT NULL,
    position INTEGER NOT NULL, preview TEXT
);
CREATE TABLE run_usage (
    run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    summary TEXT NOT NULL
);
INSERT INTO environments VALUES ('env', 'Env', 'python', '[]');
INSERT INTO sessions VALUES ('session', 'env', 'Env', 'python', '[]', 'Saved', '2026-01-01', 0);
INSERT INTO runs VALUES
    ('finished', 'session', 'Original prompt', 'completed', '2026-01-01'),
    ('active', 'session', 'Next prompt', 'running', '2026-01-02');
INSERT INTO run_events (id, run_id, kind, text) VALUES
    (10, 'finished', 'completed', 'Finished result'),
    (20, 'active', 'reasoning', 'Thinking');
INSERT INTO run_tool_executions VALUES ('active', 'call', 'shell', 'running', 0, 'partial');
INSERT INTO run_usage VALUES ('active', '{"requests":2,"tool_calls":1}');
