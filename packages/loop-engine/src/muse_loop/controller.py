"""Phase 1 最小闭环：领取、改代码、测试、独立验收、落证据。"""

from __future__ import annotations

from dataclasses import dataclass

from muse_loop.adapter import CodingAgentAdapter
from muse_loop.evidence import EvidenceStore
from muse_loop.models import (
    ActorRole,
    EngineeringContext,
    EngineeringTask,
    ExecutionBudget,
    TaskBudget,
    VerificationInput,
)
from muse_loop.postgres import PostgresTaskStore
from muse_loop.scheduler import Scheduler
from muse_loop.test_runner import TestRunner
from muse_loop.verification import IndependentVerificationGate
from muse_loop.workspace import current_commit_sha


@dataclass(frozen=True)
class LoopResult:
    task_id: str
    status: str
    reason: str = ""


class LoopController:
    def __init__(
        self,
        store: PostgresTaskStore,
        adapter: CodingAgentAdapter,
        runner: TestRunner | None = None,
        verifier: IndependentVerificationGate | None = None,
    ) -> None:
        self.store = store
        self.adapter = adapter
        self.runner = runner or TestRunner()
        self.verifier = verifier or IndependentVerificationGate(self.runner)
        self.scheduler = Scheduler(store)
        self.evidence = EvidenceStore(store)

    def create_task(
        self,
        *,
        task_id: str,
        title: str,
        description: str,
        acceptance_criteria: list[str] | tuple[str, ...],
        workspace_path: str,
        test_command: list[str] | tuple[str, ...],
        budget: TaskBudget,
        requirement_ids: list[str] | tuple[str, ...] = ("LOOP-PHASE1",),
        dependencies: list[str] | tuple[str, ...] = (),
    ) -> EngineeringTask:
        return self.store.create_task(
            task_id=task_id,
            title=title,
            description=description,
            source="human",
            priority="P1",
            requirement_ids=requirement_ids,
            acceptance_criteria=acceptance_criteria,
            budget=budget,
            test_command=test_command,
            dependencies=dependencies,
            workspace_path=workspace_path,
        )

    def run_task(
        self,
        task_id: str,
        *,
        worker_id: str,
        stop_before_complete: bool = False,
    ) -> LoopResult:
        task = self.store.get_task(task_id)
        if task.status == "BACKLOG":
            task = self.store.transition(
                task_id, "READY", role=ActorRole.HUMAN, expected_version=task.version
            )
        claimed = self.scheduler.claim(task_id, worker_id)
        if claimed is None:
            return LoopResult(task_id, self.store.get_task(task_id).status, "任务未能领取")

        task = self.store.transition(
            task_id, "EXECUTING", role=ActorRole.SCHEDULER, expected_version=claimed.version
        )
        workspace = task.workspace_path
        if not workspace:
            blocked = self.store.transition(
                task_id, "BLOCKED", role=ActorRole.SCHEDULER, expected_version=task.version
            )
            return LoopResult(task_id, blocked.status, "缺少工作区")

        execution = self.adapter.execute(
            task=task,
            workspace=workspace,
            context=EngineeringContext(summary=task.title),
            budget=ExecutionBudget(
                max_tokens=task.budget.max_tokens,
                max_duration_seconds=task.budget.max_duration_seconds,
            ),
        )
        self.store.save_run(
            run_id=execution.run_id,
            task_id=task_id,
            adapter_name=self.adapter.name,
            status=execution.status,
            workspace_path=workspace,
            commit_sha=execution.commit_sha,
            changed_files=execution.changed_files,
            usage={
                "inputTokens": execution.usage.input_tokens,
                "outputTokens": execution.usage.output_tokens,
                "cost": execution.usage.cost,
            },
        )
        self.evidence.record_execution(task_id, execution)
        if execution.status != "success" or not execution.commit_sha:
            failed = self.store.transition(
                task_id,
                "FAILED",
                role=ActorRole.SCHEDULER,
                expected_version=self.store.get_task(task_id).version,
                note="Coding Agent 执行失败",
            )
            return LoopResult(task_id, failed.status, "执行失败")

        self.store.set_commit_sha(task_id, execution.commit_sha)
        task = self.store.get_task(task_id)
        task = self.store.transition(
            task_id, "TESTING", role=ActorRole.SCHEDULER, expected_version=task.version
        )
        test_result = self.runner.run(
            workspace=workspace,
            command=task.test_command,
            commit_sha=task.current_commit_sha,
        )
        self.evidence.record_tests(task_id, test_result)
        task = self.store.get_task(task_id)
        if not test_result.passed:
            repairing = self.store.transition(
                task_id,
                "REPAIRING",
                role=ActorRole.SCHEDULER,
                expected_version=task.version,
                note="测试失败",
            )
            failed = self.store.transition(
                task_id,
                "FAILED",
                role=ActorRole.SCHEDULER,
                expected_version=repairing.version,
                note="Phase 1 不自动修复，测试失败后停止",
            )
            return LoopResult(task_id, failed.status, "测试失败")

        task = self.store.transition(
            task_id, "VERIFYING", role=ActorRole.SCHEDULER, expected_version=task.version
        )
        report = self.verifier.verify(
            VerificationInput(
                task_id=task_id,
                requirement_ids=task.requirement_ids,
                acceptance_criteria=task.acceptance_criteria,
                commit_sha=task.current_commit_sha or current_commit_sha(workspace),
                changed_files=execution.changed_files,
                test_artifacts=tuple(
                    item for item in self.store.list_evidence(task_id) if item.kind == "test"
                ),
                workspace=workspace,
                test_command=task.test_command,
            )
        )
        self.evidence.record_verification(report)
        task = self.store.get_task(task_id)
        if report.verdict != "PASS":
            nxt = "BLOCKED" if report.verdict == "BLOCKED" else "REPAIRING"
            moved = self.store.transition(
                task_id, nxt, role=ActorRole.VERIFICATION_AGENT, expected_version=task.version
            )
            return LoopResult(task_id, moved.status, f"验收 {report.verdict}")

        if stop_before_complete:
            return LoopResult(task_id, "VERIFYING", "验收已通过，按测试要求停在完成之前")

        completed = self.store.transition(
            task_id,
            "COMPLETED",
            role=ActorRole.SCHEDULER,
            expected_version=task.version,
            note="独立验收通过",
        )
        return LoopResult(task_id, completed.status)
