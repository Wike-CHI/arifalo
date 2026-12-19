-- MuseAgent Loop Engine Phase 1 核心表。
-- 任务编号使用文本（如 LOOP-001），与仓库任务记录一致。
-- 本文件面向 SQLite。JSON 以文本保存，时间戳使用 UTC ISO-8601 文本。

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS engineering_tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    priority TEXT NOT NULL,
    requirement_ids TEXT NOT NULL DEFAULT '[]',
    acceptance_criteria TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL,
    budget TEXT NOT NULL,
    repair_attempts INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    lease_owner TEXT,
    lease_expires_at TEXT,
    current_commit_sha TEXT,
    workspace_path TEXT,
    test_command TEXT NOT NULL DEFAULT '[]',
    tokens_used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    depends_on_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    PRIMARY KEY (task_id, depends_on_id),
    CHECK (task_id <> depends_on_id)
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    adapter_name TEXT NOT NULL,
    status TEXT NOT NULL,
    workspace_path TEXT,
    commit_sha TEXT,
    changed_files TEXT NOT NULL DEFAULT '[]',
    usage TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS task_checkpoints (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id TEXT,
    stage TEXT NOT NULL,
    last_completed_step TEXT,
    workspace_ref TEXT,
    commit_sha TEXT,
    context_summary TEXT NOT NULL DEFAULT '',
    completed_actions TEXT NOT NULL DEFAULT '[]',
    pending_actions TEXT NOT NULL DEFAULT '[]',
    evidence_refs TEXT NOT NULL DEFAULT '[]',
    budget_consumed TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS task_events (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id TEXT,
    event_type TEXT NOT NULL,
    event_version INTEGER NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (task_id, event_version)
);

CREATE INDEX IF NOT EXISTS idx_task_events_task
    ON task_events (task_id, event_version);

CREATE INDEX IF NOT EXISTS idx_task_events_type
    ON task_events (event_type, created_at);

CREATE TABLE IF NOT EXISTS verification_reports (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    verdict TEXT NOT NULL,
    checks TEXT NOT NULL,
    regression_risk TEXT NOT NULL,
    unresolved_issues TEXT NOT NULL DEFAULT '[]',
    verified_commit_sha TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS failure_records (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    category TEXT NOT NULL,
    root_cause_hypothesis TEXT NOT NULL DEFAULT '[]',
    affected_components TEXT NOT NULL DEFAULT '[]',
    evidence_refs TEXT NOT NULL DEFAULT '[]',
    repair_strategy TEXT NOT NULL DEFAULT '',
    retryable INTEGER NOT NULL DEFAULT 0,
    requires_human_approval INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS evidence_artifacts (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id TEXT,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    command TEXT,
    exit_code INTEGER,
    stdout TEXT,
    stderr TEXT,
    commit_sha TEXT,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS feedback_records (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    classification TEXT,
    status TEXT NOT NULL DEFAULT 'received',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS product_metrics (
    id TEXT PRIMARY KEY,
    metric_name TEXT NOT NULL,
    metric_value REAL NOT NULL,
    window_start TEXT,
    window_end TEXT,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS budget_ledger (
    id TEXT PRIMARY KEY,
    task_id TEXT REFERENCES engineering_tasks(id),
    run_id TEXT,
    tokens INTEGER NOT NULL DEFAULT 0,
    cost TEXT NOT NULL DEFAULT '0',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id TEXT PRIMARY KEY,
    task_id TEXT REFERENCES engineering_tasks(id),
    kind TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    requested_by TEXT NOT NULL,
    decided_by TEXT,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    decided_at TEXT
);

CREATE TRIGGER IF NOT EXISTS task_events_no_update
BEFORE UPDATE ON task_events
BEGIN
    SELECT RAISE(ABORT, 'task_events 是只追加日志，禁止修改或删除');
END;

CREATE TRIGGER IF NOT EXISTS task_events_no_delete
BEFORE DELETE ON task_events
BEGIN
    SELECT RAISE(ABORT, 'task_events 是只追加日志，禁止修改或删除');
END;
