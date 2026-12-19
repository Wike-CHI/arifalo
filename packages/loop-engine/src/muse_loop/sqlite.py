"""SQLite 任务存储。当前状态放关系表，历史事件只追加。"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib.resources import files
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote, urlparse

from muse_loop.gates import TransitionContext, check_transition_gates
from muse_loop.models import (
    ActorRole,
    EngineeringTask,
    EvidenceRecord,
    TaskBudget,
    VerificationCheck,
    VerificationReport,
    normalize_role,
)

RESET_TABLES = (
    "approval_requests",
    "budget_ledger",
    "product_metrics",
    "feedback_records",
    "evidence_artifacts",
    "failure_records",
    "verification_reports",
    "task_checkpoints",
    "agent_runs",
    "task_events",
    "task_dependencies",
    "engineering_tasks",
)

EVENT_TRIGGERS_SQL = """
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
"""


class ClaimError(RuntimeError):
    """领取失败：版本冲突、状态不对，或租约仍被别人持有。"""


def resolve_sqlite_path(dsn: str) -> str:
    """把文件路径或 sqlite URL 收成 SQLite 能打开的路径。"""
    value = dsn.strip()
    if value in {":memory:", "sqlite:///:memory:", "sqlite://:memory:"}:
        return ":memory:"
    if value.startswith("sqlite:"):
        parsed = urlparse(value)
        path = unquote(parsed.path)
        if parsed.netloc and parsed.netloc not in {"", "localhost"}:
            path = f"/{parsed.netloc}{path}"
        if path.startswith("/") and len(path) > 2 and path[2] == ":":
            path = path[1:]
        if path in {"", "/"}:
            raise ValueError(f"SQLite 路径无效: {dsn}")
        return path
    if "://" in value:
        raise ValueError(f"循环引擎只接受 SQLite 路径或 sqlite URL，收到: {dsn}")
    return value


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def from_iso(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    text = str(value).replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def dump_json(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def load_json(value: Any, default: Any = None) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


class SqliteTaskStore:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.path = resolve_sqlite_path(dsn)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if self.path != ":memory:":
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        if self.path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def migrate(self) -> None:
        sql = files("muse_loop").joinpath("sql/001_init.sql").read_text(encoding="utf-8")
        with self.connect() as conn:
            conn.executescript(sql)
            conn.execute("PRAGMA foreign_keys = ON")

    def reset_for_tests(self) -> None:
        with self.connect() as conn:
            conn.execute("DROP TRIGGER IF EXISTS task_events_no_update")
            conn.execute("DROP TRIGGER IF EXISTS task_events_no_delete")
            for table in RESET_TABLES:
                conn.execute(f"DELETE FROM {table}")
            conn.executescript(EVENT_TRIGGERS_SQL)

    def create_task(
        self,
        *,
        task_id: str,
        title: str,
        description: str,
        source: str,
        priority: str,
        requirement_ids: list[str] | tuple[str, ...],
        acceptance_criteria: list[str] | tuple[str, ...],
        budget: TaskBudget,
        test_command: list[str] | tuple[str, ...],
        dependencies: list[str] | tuple[str, ...] = (),
        workspace_path: str | None = None,
        status: str = "BACKLOG",
    ) -> EngineeringTask:
        now = to_iso(utc_now())
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO engineering_tasks (
                    id, title, description, source, priority, requirement_ids,
                    acceptance_criteria, status, budget, workspace_path, test_command,
                    created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    task_id,
                    title,
                    description,
                    source,
                    priority,
                    dump_json(list(requirement_ids)),
                    dump_json(list(acceptance_criteria)),
                    status,
                    dump_json(budget.to_dict()),
                    workspace_path,
                    dump_json(list(test_command)),
                    now,
                    now,
                ),
            )
            for depends_on in dependencies:
                conn.execute(
                    "INSERT INTO task_dependencies (task_id, depends_on_id) VALUES (?, ?)",
                    (task_id, depends_on),
                )
            self._append_event(conn, task_id, "task.created", {"status": status, "title": title})
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> EngineeringTask:
        with self.connect() as conn:
            row = row_to_dict(
                conn.execute("SELECT * FROM engineering_tasks WHERE id = ?", (task_id,)).fetchone()
            )
            if row is None:
                raise KeyError(f"任务不存在: {task_id}")
            deps = conn.execute(
                "SELECT depends_on_id FROM task_dependencies WHERE task_id = ? ORDER BY depends_on_id",
                (task_id,),
            ).fetchall()
        return self._task_from_row(row, tuple(item["depends_on_id"] for item in deps))

    def list_ready_tasks(self) -> list[EngineeringTask]:
        now = to_iso(utc_now())
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM engineering_tasks
                WHERE status = 'READY'
                  AND (lease_owner IS NULL OR lease_expires_at IS NULL OR lease_expires_at < ?)
                ORDER BY CASE priority
                    WHEN 'P0' THEN 0 WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3
                END, created_at
                """,
                (now,),
            ).fetchall()
            tasks = []
            for raw in rows:
                row = row_to_dict(raw)
                assert row is not None
                deps = conn.execute(
                    "SELECT depends_on_id FROM task_dependencies WHERE task_id = ?",
                    (row["id"],),
                ).fetchall()
                tasks.append(self._task_from_row(row, tuple(item["depends_on_id"] for item in deps)))
        return tasks

    def dependencies_satisfied(self, task: EngineeringTask) -> bool:
        if not task.dependencies:
            return True
        placeholders = ", ".join("?" for _ in task.dependencies)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT id, status FROM engineering_tasks WHERE id IN ({placeholders})",
                list(task.dependencies),
            ).fetchall()
        found = {row["id"]: row["status"] for row in rows}
        return all(found.get(dep) in {"COMPLETED", "CLOSED"} for dep in task.dependencies)

    def claim_task(
        self,
        task_id: str,
        *,
        worker_id: str,
        expected_version: int,
        lease_seconds: int = 120,
    ) -> EngineeringTask:
        now = utc_now()
        expires = to_iso(now + timedelta(seconds=lease_seconds))
        stamp = to_iso(now)
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = row_to_dict(
                conn.execute(
                    """
                    UPDATE engineering_tasks
                    SET lease_owner = ?,
                        lease_expires_at = ?,
                        version = version + 1,
                        updated_at = ?
                    WHERE id = ?
                      AND status = 'READY'
                      AND version = ?
                      AND (
                            lease_owner IS NULL
                            OR lease_expires_at IS NULL
                            OR lease_expires_at < ?
                            OR lease_owner = ?
                      )
                    RETURNING *
                    """,
                    (worker_id, expires, stamp, task_id, expected_version, stamp, worker_id),
                ).fetchone()
            )
            if row is None:
                raise ClaimError(f"任务 {task_id} 领取失败，版本或租约已变化")
            self._append_event(
                conn,
                task_id,
                "task.claimed",
                {"workerId": worker_id, "version": row["version"]},
            )
        return self.get_task(task_id)

    def transition(
        self,
        task_id: str,
        nxt: str,
        *,
        role: ActorRole | str,
        expected_version: int,
        note: str = "",
    ) -> EngineeringTask:
        task = self.get_task(task_id)
        if task.version != expected_version:
            raise ClaimError(f"任务 {task_id} 版本冲突：期望 {expected_version}，实际 {task.version}")
        context = self._gate_context(task, role)
        check_transition_gates(task, nxt, context)
        repair_attempts = task.repair_attempts + (1 if nxt == "REPAIRING" else 0)
        clear_lease = nxt in {"COMPLETED", "FAILED", "BLOCKED", "CANCELLED", "CLOSED", "READY"}
        stamp = to_iso(utc_now())
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = row_to_dict(
                conn.execute(
                    """
                    UPDATE engineering_tasks
                    SET status = ?,
                        repair_attempts = ?,
                        version = version + 1,
                        lease_owner = CASE WHEN ? THEN NULL ELSE lease_owner END,
                        lease_expires_at = CASE WHEN ? THEN NULL ELSE lease_expires_at END,
                        updated_at = ?
                    WHERE id = ? AND version = ? AND status = ?
                    RETURNING *
                    """,
                    (
                        nxt,
                        repair_attempts,
                        1 if clear_lease else 0,
                        1 if clear_lease else 0,
                        stamp,
                        task_id,
                        expected_version,
                        task.status,
                    ),
                ).fetchone()
            )
            if row is None:
                raise ClaimError(f"任务 {task_id} 状态更新失败，版本已变化")
            self._append_event(
                conn,
                task_id,
                f"task.{nxt.lower()}",
                {
                    "from": task.status,
                    "to": nxt,
                    "role": normalize_role(role).value,
                    "note": note,
                },
            )
            if nxt == "COMPLETED":
                self._append_event(conn, task_id, "task.completed", {"commitSha": task.current_commit_sha})
        return self.get_task(task_id)

    def set_commit_sha(self, task_id: str, commit_sha: str) -> EngineeringTask:
        stamp = to_iso(utc_now())
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE engineering_tasks
                SET current_commit_sha = ?, version = version + 1, updated_at = ?
                WHERE id = ?
                """,
                (commit_sha, stamp, task_id),
            )
            self._append_event(conn, task_id, "task.commit_updated", {"commitSha": commit_sha})
        return self.get_task(task_id)

    def append_event(
        self,
        task_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._append_event(conn, task_id, event_type, payload or {}, run_id)

    def list_events(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, task_id, run_id, event_type, event_version, payload, created_at
                FROM task_events
                WHERE task_id = ?
                ORDER BY event_version
                """,
                (task_id,),
            ).fetchall()
        events = []
        for raw in rows:
            item = row_to_dict(raw)
            assert item is not None
            item["payload"] = load_json(item["payload"], {})
            events.append(item)
        return events

    def save_run(
        self,
        *,
        run_id: str,
        task_id: str,
        adapter_name: str,
        status: str,
        workspace_path: str | None,
        commit_sha: str | None,
        changed_files: tuple[str, ...] | list[str],
        usage: dict[str, Any],
    ) -> None:
        stamp = to_iso(utc_now())
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO agent_runs (
                    id, task_id, adapter_name, status, workspace_path, commit_sha,
                    changed_files, usage, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    task_id,
                    adapter_name,
                    status,
                    workspace_path,
                    commit_sha,
                    dump_json(list(changed_files)),
                    dump_json(usage),
                    stamp,
                ),
            )
            self._append_event(
                conn,
                task_id,
                "agent.run.finished",
                {"runId": run_id, "status": status, "commitSha": commit_sha},
                run_id,
            )

    def save_evidence(self, record: EvidenceRecord, run_id: str | None = None) -> EvidenceRecord:
        evidence_id = record.evidence_id or str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO evidence_artifacts (
                    id, task_id, run_id, kind, source, command, exit_code,
                    stdout, stderr, commit_sha, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    record.task_id,
                    run_id,
                    record.kind,
                    record.source,
                    dump_json(list(record.command) if record.command else None),
                    record.exit_code,
                    record.stdout,
                    record.stderr,
                    record.commit_sha,
                    dump_json(record.payload),
                ),
            )
            event_type = "test.passed" if record.kind == "test" and record.exit_code == 0 else (
                "test.failed" if record.kind == "test" else "evidence.recorded"
            )
            self._append_event(
                conn,
                record.task_id,
                event_type,
                {"evidenceId": evidence_id, "kind": record.kind, "commitSha": record.commit_sha},
                run_id,
            )
        return EvidenceRecord(
            task_id=record.task_id,
            kind=record.kind,
            source=record.source,
            command=record.command,
            exit_code=record.exit_code,
            stdout=record.stdout,
            stderr=record.stderr,
            commit_sha=record.commit_sha,
            payload=record.payload,
            evidence_id=evidence_id,
        )

    def list_evidence(self, task_id: str) -> list[EvidenceRecord]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM evidence_artifacts
                WHERE task_id = ?
                ORDER BY created_at, id
                """,
                (task_id,),
            ).fetchall()
        records = []
        for raw in rows:
            row = row_to_dict(raw)
            assert row is not None
            command = load_json(row["command"])
            records.append(
                EvidenceRecord(
                    task_id=row["task_id"],
                    kind=row["kind"],
                    source=row["source"],
                    command=tuple(command) if command else None,
                    exit_code=row["exit_code"],
                    stdout=row["stdout"] or "",
                    stderr=row["stderr"] or "",
                    commit_sha=row["commit_sha"],
                    payload=load_json(row["payload"], {}),
                    evidence_id=str(row["id"]),
                )
            )
        return records

    def save_verification(self, report: VerificationReport) -> VerificationReport:
        report_id = report.report_id or str(uuid.uuid4())
        checks = [
            {
                "name": item.name,
                "passed": item.passed,
                "evidenceRef": item.evidence_ref,
                "reason": item.reason,
            }
            for item in report.checks
        ]
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO verification_reports (
                    id, task_id, verdict, checks, regression_risk,
                    unresolved_issues, verified_commit_sha
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    report.task_id,
                    report.verdict,
                    dump_json(checks),
                    report.regression_risk,
                    dump_json(list(report.unresolved_issues)),
                    report.verified_commit_sha,
                ),
            )
            event = {
                "PASS": "verification.passed",
                "FAIL": "verification.failed",
                "BLOCKED": "verification.blocked",
            }[report.verdict]
            self._append_event(
                conn,
                report.task_id,
                event,
                {"reportId": report_id, "verifiedCommitSha": report.verified_commit_sha},
            )
        return VerificationReport(
            task_id=report.task_id,
            verdict=report.verdict,
            checks=report.checks,
            regression_risk=report.regression_risk,
            unresolved_issues=report.unresolved_issues,
            verified_commit_sha=report.verified_commit_sha,
            created_at=report.created_at,
            report_id=report_id,
        )

    def list_verifications(self, task_id: str) -> list[VerificationReport]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM verification_reports
                WHERE task_id = ?
                ORDER BY created_at, id
                """,
                (task_id,),
            ).fetchall()
        reports = []
        for raw in rows:
            row = row_to_dict(raw)
            assert row is not None
            checks = tuple(
                VerificationCheck(
                    name=item["name"],
                    passed=bool(item["passed"]),
                    evidence_ref=item.get("evidenceRef"),
                    reason=item.get("reason"),
                )
                for item in load_json(row["checks"], [])
            )
            created = row["created_at"]
            reports.append(
                VerificationReport(
                    task_id=row["task_id"],
                    verdict=row["verdict"],
                    checks=checks,
                    regression_risk=row["regression_risk"],
                    unresolved_issues=tuple(load_json(row["unresolved_issues"], [])),
                    verified_commit_sha=row["verified_commit_sha"],
                    created_at=created.isoformat() if isinstance(created, datetime) else str(created),
                    report_id=str(row["id"]),
                )
            )
        return reports

    def _gate_context(self, task: EngineeringTask, role: ActorRole | str) -> TransitionContext:
        evidence = self.list_evidence(task.id)
        has_test = any(
            item.kind == "test"
            and item.source == "test_runner"
            and item.commit_sha == task.current_commit_sha
            for item in evidence
        )
        reports = self.list_verifications(task.id)
        latest = reports[-1] if reports else None
        return TransitionContext(
            role=role,
            has_test_evidence=has_test,
            verification_verdict=latest.verdict if latest else None,
            verified_commit_sha=latest.verified_commit_sha if latest else None,
        )

    def _append_event(
        self,
        conn: sqlite3.Connection,
        task_id: str,
        event_type: str,
        payload: dict[str, Any],
        run_id: str | None = None,
    ) -> None:
        current = conn.execute(
            "SELECT COALESCE(MAX(event_version), 0) AS version FROM task_events WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        version = int(current["version"]) + 1
        conn.execute(
            """
            INSERT INTO task_events (id, task_id, run_id, event_type, event_version, payload)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), task_id, run_id, event_type, version, dump_json(payload)),
        )

    def _task_from_row(self, row: dict[str, Any], dependencies: tuple[str, ...]) -> EngineeringTask:
        command = load_json(row["test_command"], [])
        return EngineeringTask(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            source=row["source"],
            priority=row["priority"],
            requirement_ids=tuple(load_json(row["requirement_ids"], [])),
            acceptance_criteria=tuple(load_json(row["acceptance_criteria"], [])),
            dependencies=dependencies,
            status=row["status"],
            budget=TaskBudget.from_dict(load_json(row["budget"], {})),
            repair_attempts=row["repair_attempts"],
            version=row["version"],
            lease_owner=row["lease_owner"],
            lease_expires_at=from_iso(row["lease_expires_at"]),
            current_commit_sha=row["current_commit_sha"],
            workspace_path=row["workspace_path"],
            test_command=tuple(command),
            tokens_used=row["tokens_used"],
            created_at=from_iso(row["created_at"]),
        )
