"""执行、测试和验收证据的落库入口。"""

from __future__ import annotations

from muse_loop.models import EvidenceRecord, ExecutionResult, TestRunResult, VerificationReport
from muse_loop.postgres import PostgresTaskStore


class EvidenceStore:
    def __init__(self, store: PostgresTaskStore) -> None:
        self.store = store

    def record_execution(self, task_id: str, result: ExecutionResult) -> EvidenceRecord:
        record = EvidenceRecord(
            task_id=task_id,
            kind="execution",
            source="coding_adapter",
            command=None,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
            commit_sha=result.commit_sha,
            payload={
                "runId": result.run_id,
                "status": result.status,
                "changedFiles": list(result.changed_files),
            },
        )
        return self.store.save_evidence(record, run_id=result.run_id)

    def record_tests(self, task_id: str, result: TestRunResult) -> EvidenceRecord:
        return self.store.save_evidence(EvidenceRecord.from_test_result(task_id, result))

    def record_verification(self, report: VerificationReport) -> VerificationReport:
        saved = self.store.save_verification(report)
        self.store.save_evidence(
            EvidenceRecord(
                task_id=report.task_id,
                kind="verification",
                source="verification_gate",
                commit_sha=report.verified_commit_sha,
                payload={"verdict": report.verdict, "reportId": saved.report_id},
            )
        )
        return saved
