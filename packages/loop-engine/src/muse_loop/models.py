"""Loop Engine 的任务、执行和验收数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class ActorRole(str, Enum):
    HUMAN = "human"
    SCHEDULER = "scheduler"
    CODING_AGENT = "coding_agent"
    TEST_RUNNER = "test_runner"
    VERIFICATION_AGENT = "verification_agent"


def normalize_role(role: ActorRole | str) -> ActorRole:
    if isinstance(role, ActorRole):
        return role
    return ActorRole(str(role))


@dataclass(frozen=True)
class TaskBudget:
    max_tokens: int
    max_duration_seconds: int
    max_retries: int

    def to_dict(self) -> dict[str, int]:
        return {
            "maxTokens": self.max_tokens,
            "maxDurationSeconds": self.max_duration_seconds,
            "maxRetries": self.max_retries,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TaskBudget":
        return cls(
            max_tokens=int(payload.get("maxTokens", payload.get("max_tokens", 0))),
            max_duration_seconds=int(
                payload.get("maxDurationSeconds", payload.get("max_duration_seconds", 0))
            ),
            max_retries=int(payload.get("maxRetries", payload.get("max_retries", 0))),
        )


@dataclass(frozen=True)
class EngineeringTask:
    id: str
    title: str
    description: str
    source: str
    priority: str
    requirement_ids: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    dependencies: tuple[str, ...]
    status: str
    budget: TaskBudget
    repair_attempts: int = 0
    version: int = 1
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None
    current_commit_sha: str | None = None
    workspace_path: str | None = None
    test_command: tuple[str, ...] = ()
    tokens_used: int = 0
    created_at: datetime | None = None


@dataclass(frozen=True)
class EngineeringContext:
    summary: str
    documents: tuple[str, ...] = ()
    history: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExecutionBudget:
    max_tokens: int
    max_duration_seconds: int


@dataclass(frozen=True)
class ExecutionUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class ExecutionResult:
    run_id: str
    status: str
    changed_files: tuple[str, ...]
    artifacts: tuple[str, ...]
    usage: ExecutionUsage
    commit_sha: str | None = None
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None


@dataclass(frozen=True)
class TestRunResult:
    command: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str
    commit_sha: str
    passed: bool
    evidence_kind: str = "real_command"
    duration_ms: int = 0


@dataclass(frozen=True)
class EvidenceRecord:
    task_id: str
    kind: str
    source: str
    command: tuple[str, ...] | None = None
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    commit_sha: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    evidence_id: str | None = None

    @classmethod
    def from_test_result(cls, task_id: str, result: TestRunResult) -> "EvidenceRecord":
        return cls(
            task_id=task_id,
            kind="test",
            source="test_runner",
            command=result.command,
            exit_code=result.exit_code,
            stdout=result.stdout,
            stderr=result.stderr,
            commit_sha=result.commit_sha,
            payload={"passed": result.passed, "evidenceKind": result.evidence_kind},
        )


@dataclass(frozen=True)
class VerificationInput:
    task_id: str
    requirement_ids: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    commit_sha: str
    changed_files: tuple[str, ...]
    test_artifacts: tuple[EvidenceRecord, ...]
    workspace: str
    test_command: tuple[str, ...]


@dataclass(frozen=True)
class VerificationCheck:
    name: str
    passed: bool
    evidence_ref: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class VerificationReport:
    task_id: str
    verdict: str
    checks: tuple[VerificationCheck, ...]
    regression_risk: str
    unresolved_issues: tuple[str, ...]
    verified_commit_sha: str
    created_at: str
    report_id: str | None = None
