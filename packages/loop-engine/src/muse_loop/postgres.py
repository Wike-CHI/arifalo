"""PostgreSQL 任务存储。当前状态放关系表，历史事件只追加。"""

from __future__ import annotations

import uuid
from datetime import datetime
from importlib.resources import files
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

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


class ClaimError(RuntimeError):
    """领取失败：版本冲突、状态不对，或租约仍被别人持有。"""


class PostgresTaskStore:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def migrate(self) -> None:
        sql = files("muse_loop").joinpath("sql/001_init.sql").read_text(encoding="utf-8")
        with self.connect() as conn:
            conn.execute(sql)
            conn.commit()

    def reset_for_tests(self) -> None:
        with self.connect() as conn:
            conn.execute("TRUNCATE " + ", ".join(RESET_TABLES) + " CASCADE")
            conn.commit()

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
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO engineering_tasks (
                    id, title, description, source, priority, requirement_ids,
                    acceptance_criteria, status, budget, workspace_path, test_command
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    task_id,
                    title,
                    description,
                    source,
                    priority,
                    Jsonb(list(requirement_ids)),
                    Jsonb(list(acceptance_criteria)),
                    status,
                    Jsonb(budget.to_dict()),
                    workspace_path,
                    Jsonb(list(test_command)),
                ),
            )
            for depends_on in dependencies:
                conn.execute(
                    "INSERT INTO task_dependencies (task_id, depends_on_id) VALUES (%s, %s)",
                    (task_id, depends_on),
                )
            self._append_event(conn, task_id, "task.created", {"status": status, "title": title})
            conn.commit()
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> EngineeringTask:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM engineering_tasks WHERE id = %s", (task_id,)).fetchone()
            if row is None:
                raise KeyError(f"任务不存在: {task_id}")
            deps = conn.execute(
                "SELECT depends_on_id FROM task_dependencies WHERE task_id = %s ORDER BY depends_on_id",
                (task_id,),
            ).fetchall()
        return self._task_from_row(row, tuple(item["depends_on_id"] for item in deps))

    def list_ready_tasks(self) -> list[EngineeringTask]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM engineering_tasks
                WHERE status = 'READY'
                  AND (lease_owner IS NULL OR lease_expires_at IS NULL OR lease_expires_at < NOW())
                ORDER BY CASE priority
                    WHEN 'P0' THEN 0 WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3
                END, created_at
                """
            ).fetchall()
            tasks = []
            for row in rows:
                deps = conn.execute(
                    "SELECT depends_on_id FROM task_dependencies WHERE task_id = %s",
                    (row["id"],),
                ).fetchall()
                tasks.append(self._task_from_row(row, tuple(item["depends_on_id"] for item in deps)))
        return tasks

    def dependencies_satisfied(self, task: EngineeringTask) -> bool:
        if not task.dependencies:
            return True
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, status FROM engineering_tasks WHERE id = ANY(%s)",
                (list(task.dependencies),),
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
        with self.connect() as conn:
            row = conn.execute(
                """
                UPDATE engineering_tasks
                SET lease_owner = %s,
                    lease_expires_at = NOW() + (%s * INTERVAL '1 second'),
                    version = version + 1,
                    updated_at = NOW()
                WHERE id = %s
                  AND status = 'READY'
                  AND version = %s
                  AND (
                        lease_owner IS NULL
                        OR lease_expires_at IS NULL
                        OR lease_expires_at < NOW()
                        OR lease_owner = %s
                  )
                RETURNING *
                """,
                (worker_id, lease_seconds, task_id, expected_version, worker_id),
            ).fetchone()
            if row is None:
                conn.rollback()
                raise ClaimError(f"任务 {task_id} 领取失败，版本或租约已变化")
            self._append_event(
                conn,
                task_id,
                "task.claimed",
                {"workerId": worker_id, "version": row["version"]},
            )
            conn.commit()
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
        with self.connect() as conn:
            row = conn.execute(
                """
                UPDATE engineering_tasks
                SET status = %s,
                    repair_attempts = %s,
                    version = version + 1,
                    lease_owner = CASE WHEN %s THEN NULL ELSE lease_owner END,
                    lease_expires_at = CASE WHEN %s THEN NULL ELSE lease_expires_at END,
                    updated_at = NOW()
                WHERE id = %s AND version = %s AND status = %s
                RETURNING *
                """,
                (nxt, repair_attempts, clear_lease, clear_lease, task_id, expected_version, task.status),
            ).fetchone()
            if row is None:
                conn.rollback()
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
            conn.commit()
        return self.get_task(task_id)

    def set_commit_sha(self, task_id: str, commit_sha: str) -> EngineeringTask:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE engineering_tasks
                SET current_commit_sha = %s, version = version + 1, updated_at = NOW()
                WHERE id = %s
                """,
                (commit_sha, task_id),
            )
            self._append_event(conn, task_id, "task.commit_updated", {"commitSha": commit_sha})
            conn.commit()
        return self.get_task(task_id)

    def append_event(
        self,
        task_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> None:
        with self.connect() as conn:
            self._append_event(conn, task_id, event_type, payload or {}, run_id)
            conn.commit()

    def list_events(self, task_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, task_id, run_id, event_type, event_version, payload, created_at
                FROM task_events
                WHERE task_id = %s
                ORDER BY event_version
                """,
                (task_id,),
            ).fetchall()
        return [dict(row) for row in rows]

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
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_runs (
                    id, task_id, adapter_name, status, workspace_path, commit_sha,
                    changed_files, usage, finished_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    run_id,
                    task_id,
                    adapter_name,
                    status,
                    workspace_path,
                    commit_sha,
                    Jsonb(list(changed_files)),
                    Jsonb(usage),
                ),
            )
            self._append_event(
                conn,
                task_id,
                "agent.run.finished",
                {"runId": run_id, "status": status, "commitSha": commit_sha},
                run_id,
            )
            conn.commit()

    def save_evidence(self, record: EvidenceRecord, run_id: str | None = None) -> EvidenceRecord:
        evidence_id = record.evidence_id or str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO evidence_artifacts (
                    id, task_id, run_id, kind, source, command, exit_code,
                    stdout, stderr, commit_sha, payload
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    evidence_id,
                    record.task_id,
                    run_id,
                    record.kind,
                    record.source,
                    Jsonb(list(record.command) if record.command else None),
                    record.exit_code,
                    record.stdout,
                    record.stderr,
                    record.commit_sha,
                    Jsonb(record.payload),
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
            conn.commit()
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
                WHERE task_id = %s
                ORDER BY created_at, id
                """,
                (task_id,),
            ).fetchall()
        records = []
        for row in rows:
            command = row["command"]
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
                    payload=row["payload"] or {},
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
            conn.execute(
                """
                INSERT INTO verification_reports (
                    id, task_id, verdict, checks, regression_risk,
                    unresolved_issues, verified_commit_sha
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    report_id,
                    report.task_id,
                    report.verdict,
                    Jsonb(checks),
                    report.regression_risk,
                    Jsonb(list(report.unresolved_issues)),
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
            conn.commit()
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
                WHERE task_id = %s
                ORDER BY created_at, id
                """,
                (task_id,),
            ).fetchall()
        reports = []
        for row in rows:
            checks = tuple(
                VerificationCheck(
                    name=item["name"],
                    passed=bool(item["passed"]),
                    evidence_ref=item.get("evidenceRef"),
                    reason=item.get("reason"),
                )
                for item in row["checks"]
            )
            reports.append(
                VerificationReport(
                    task_id=row["task_id"],
                    verdict=row["verdict"],
                    checks=checks,
                    regression_risk=row["regression_risk"],
                    unresolved_issues=tuple(row["unresolved_issues"] or []),
                    verified_commit_sha=row["verified_commit_sha"],
                    created_at=row["created_at"].isoformat()
                    if isinstance(row["created_at"], datetime)
                    else str(row["created_at"]),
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
        conn: psycopg.Connection,
        task_id: str,
        event_type: str,
        payload: dict[str, Any],
        run_id: str | None = None,
    ) -> None:
        current = conn.execute(
            "SELECT COALESCE(MAX(event_version), 0) AS version FROM task_events WHERE task_id = %s",
            (task_id,),
        ).fetchone()
        version = int(current["version"]) + 1
        conn.execute(
            """
            INSERT INTO task_events (id, task_id, run_id, event_type, event_version, payload)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (str(uuid.uuid4()), task_id, run_id, event_type, version, Jsonb(payload)),
        )

    def _task_from_row(self, row: dict[str, Any], dependencies: tuple[str, ...]) -> EngineeringTask:
        command = row["test_command"] or []
        return EngineeringTask(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            source=row["source"],
            priority=row["priority"],
            requirement_ids=tuple(row["requirement_ids"] or []),
            acceptance_criteria=tuple(row["acceptance_criteria"] or []),
            dependencies=dependencies,
            status=row["status"],
            budget=TaskBudget.from_dict(row["budget"]),
            repair_attempts=row["repair_attempts"],
            version=row["version"],
            lease_owner=row["lease_owner"],
            lease_expires_at=row["lease_expires_at"],
            current_commit_sha=row["current_commit_sha"],
            workspace_path=row["workspace_path"],
            test_command=tuple(command),
            tokens_used=row["tokens_used"],
            created_at=row["created_at"],
        )
