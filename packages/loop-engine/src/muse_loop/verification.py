"""独立验收门禁。不继承 Coding Agent 对自己实现的判断。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from muse_loop.models import VerificationCheck, VerificationInput, VerificationReport
from muse_loop.test_runner import TestRunner
from muse_loop.workspace import current_commit_sha

REAL_TEST_SOURCES = {"test_runner", "verification_gate"}
REJECTED_KINDS = {"mock", "self_report", "model_generated"}
REJECTED_SOURCES = {"coding_agent_self_report", "model", "mock"}


class IndependentVerificationGate:
    def __init__(self, runner: TestRunner | None = None) -> None:
        self.runner = runner or TestRunner()

    def verify(self, payload: VerificationInput) -> VerificationReport:
        checks: list[VerificationCheck] = []
        unresolved: list[str] = []
        workspace = Path(payload.workspace)
        actual_sha = current_commit_sha(workspace) if workspace.exists() else ""

        sha_ok = actual_sha == payload.commit_sha
        checks.append(
            VerificationCheck(
                name="commit_sha_matches_workspace",
                passed=sha_ok,
                reason=None if sha_ok else f"工作区是 {actual_sha}，验收输入是 {payload.commit_sha}",
            )
        )

        real_tests = [
            item
            for item in payload.test_artifacts
            if item.kind == "test"
            and item.source in REAL_TEST_SOURCES
            and item.kind not in REJECTED_KINDS
            and item.source not in REJECTED_SOURCES
        ]
        fake_tests = [
            item
            for item in payload.test_artifacts
            if item.kind in REJECTED_KINDS or item.source in REJECTED_SOURCES
        ]
        if fake_tests:
            checks.append(
                VerificationCheck(
                    name="reject_mock_or_self_report",
                    passed=False,
                    reason="Mock 或模型自述不能当作独立测试证据",
                )
            )
            unresolved.append("提交了不被接受的测试证据")
            return self._report(payload, "FAIL", checks, unresolved, actual_sha or payload.commit_sha)
        if not real_tests:
            checks.append(
                VerificationCheck(
                    name="real_test_evidence_present",
                    passed=False,
                    reason="缺少真实测试证据",
                )
            )
            unresolved.append("缺少真实测试证据")
            return self._report(payload, "BLOCKED", checks, unresolved, actual_sha or payload.commit_sha)

        matching = [item for item in real_tests if item.commit_sha == payload.commit_sha]
        evidence_ok = bool(matching) and all(item.exit_code == 0 for item in matching)
        checks.append(
            VerificationCheck(
                name="recorded_tests_passed_on_commit",
                passed=evidence_ok,
                evidence_ref=matching[-1].evidence_id if matching else None,
                reason=None if evidence_ok else "记录中的测试未通过，或不属于当前提交",
            )
        )

        rerun = self.runner.run(
            workspace=payload.workspace,
            command=payload.test_command,
            commit_sha=payload.commit_sha,
        )
        checks.append(
            VerificationCheck(
                name="independent_rerun",
                passed=rerun.passed and rerun.commit_sha == payload.commit_sha,
                reason=None if rerun.passed else (rerun.stderr or rerun.stdout or "独立复跑失败"),
            )
        )

        for criterion in payload.acceptance_criteria:
            if criterion.startswith("文件存在:"):
                relative = criterion.split(":", 1)[1]
                exists = (workspace / relative).exists()
                checks.append(
                    VerificationCheck(
                        name=f"criterion:{criterion}",
                        passed=exists,
                        reason=None if exists else f"缺少文件 {relative}",
                    )
                )
            elif criterion in {"测试通过", "tests must pass"}:
                checks.append(
                    VerificationCheck(
                        name=f"criterion:{criterion}",
                        passed=rerun.passed,
                        reason=None if rerun.passed else "验收标准要求测试通过",
                    )
                )

        if fake_tests or not sha_ok or not evidence_ok or not rerun.passed or any(not item.passed for item in checks):
            verdict = "FAIL"
            unresolved.extend(item.reason or item.name for item in checks if not item.passed)
        else:
            verdict = "PASS"

        return self._report(payload, verdict, checks, tuple(dict.fromkeys(unresolved)), actual_sha)

    def _report(
        self,
        payload: VerificationInput,
        verdict: str,
        checks: list[VerificationCheck],
        unresolved: list[str] | tuple[str, ...],
        verified_sha: str,
    ) -> VerificationReport:
        risk = "low" if verdict == "PASS" else "high"
        return VerificationReport(
            task_id=payload.task_id,
            verdict=verdict,
            checks=tuple(checks),
            regression_risk=risk,
            unresolved_issues=tuple(unresolved),
            verified_commit_sha=verified_sha,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
