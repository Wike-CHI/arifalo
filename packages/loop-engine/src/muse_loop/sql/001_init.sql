-- MuseAgent Loop Engine Phase 1 核心表。
-- 任务编号使用文本（如 LOOP-001），与仓库任务记录一致。

CREATE TABLE IF NOT EXISTS engineering_tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    priority TEXT NOT NULL,
    requirement_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    acceptance_criteria JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL,
    budget JSONB NOT NULL,
    repair_attempts INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    lease_owner TEXT,
    lease_expires_at TIMESTAMPTZ,
    current_commit_sha TEXT,
    workspace_path TEXT,
    test_command JSONB NOT NULL DEFAULT '[]'::jsonb,
    tokens_used INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    depends_on_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    PRIMARY KEY (task_id, depends_on_id),
    CHECK (task_id <> depends_on_id)
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    adapter_name TEXT NOT NULL,
    status TEXT NOT NULL,
    workspace_path TEXT,
    commit_sha TEXT,
    changed_files JSONB NOT NULL DEFAULT '[]'::jsonb,
    usage JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS task_checkpoints (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id UUID,
    stage TEXT NOT NULL,
    last_completed_step TEXT,
    workspace_ref TEXT,
    commit_sha TEXT,
    context_summary TEXT NOT NULL DEFAULT '',
    completed_actions JSONB NOT NULL DEFAULT '[]'::jsonb,
    pending_actions JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    budget_consumed JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS task_events (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id UUID,
    event_type TEXT NOT NULL,
    event_version INTEGER NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (task_id, event_version)
);

CREATE INDEX IF NOT EXISTS idx_task_events_task
    ON task_events (task_id, event_version);

CREATE INDEX IF NOT EXISTS idx_task_events_type
    ON task_events (event_type, created_at);

CREATE TABLE IF NOT EXISTS verification_reports (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    verdict TEXT NOT NULL,
    checks JSONB NOT NULL,
    regression_risk TEXT NOT NULL,
    unresolved_issues JSONB NOT NULL DEFAULT '[]'::jsonb,
    verified_commit_sha TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS failure_records (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    category TEXT NOT NULL,
    root_cause_hypothesis JSONB NOT NULL DEFAULT '[]'::jsonb,
    affected_components JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    repair_strategy TEXT NOT NULL DEFAULT '',
    retryable BOOLEAN NOT NULL DEFAULT FALSE,
    requires_human_approval BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS evidence_artifacts (
    id UUID PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES engineering_tasks(id),
    run_id UUID,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    command JSONB,
    exit_code INTEGER,
    stdout TEXT,
    stderr TEXT,
    commit_sha TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS feedback_records (
    id UUID PRIMARY KEY,
    source TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    classification TEXT,
    status TEXT NOT NULL DEFAULT 'received',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS product_metrics (
    id UUID PRIMARY KEY,
    metric_name TEXT NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    window_start TIMESTAMPTZ,
    window_end TIMESTAMPTZ,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS budget_ledger (
    id UUID PRIMARY KEY,
    task_id TEXT REFERENCES engineering_tasks(id),
    run_id UUID,
    tokens INTEGER NOT NULL DEFAULT 0,
    cost NUMERIC(12, 6) NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY,
    task_id TEXT REFERENCES engineering_tasks(id),
    kind TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    requested_by TEXT NOT NULL,
    decided_by TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);

CREATE OR REPLACE FUNCTION forbid_task_event_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'task_events 是只追加日志，禁止修改或删除';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS task_events_no_update ON task_events;
CREATE TRIGGER task_events_no_update
    BEFORE UPDATE OR DELETE ON task_events
    FOR EACH ROW
    EXECUTE FUNCTION forbid_task_event_mutation();
