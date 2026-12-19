"""状态转移的前置条件。状态机合法还不够，还要看角色和证据。"""

from __future__ import annotations

from dataclasses import dataclass

from muse_loop.models import ActorRole, EngineeringTask, normalize_role
from muse_loop.state_machine import require_transition


@dataclass(frozen=True)
class TransitionContext:
    role: ActorRole | str
    has_test_evidence: bool = False
    verification_verdict: str | None = None
    verified_commit_sha: str | None = None


def check_transition_gates(task: EngineeringTask, nxt: str, context: TransitionContext) -> None:
    require_transition(task.status, nxt)
    role = normalize_role(context.role)

    if nxt == "VERIFYING" and not context.has_test_evidence:
        raise PermissionError("没有测试结果，不能进入 VERIFYING")

    if nxt == "COMPLETED":
        if role == ActorRole.CODING_AGENT:
            raise PermissionError("Coding Agent 不能自行把任务标成 COMPLETED")
        if context.verification_verdict != "PASS":
            raise PermissionError("没有独立验收通过证据，不能进入 COMPLETED")
        if not context.verified_commit_sha or context.verified_commit_sha != task.current_commit_sha:
            raise PermissionError("验收提交版本与当前提交不一致，不能进入 COMPLETED")
        if not context.has_test_evidence:
            raise PermissionError("没有真实测试证据，不能进入 COMPLETED")

    if task.status == "BLOCKED" and nxt in {"READY", "PLANNING", "CANCELLED"}:
        if role != ActorRole.HUMAN:
            raise PermissionError("BLOCKED 不能由普通 Coding Agent 或其他执行角色擅自解除")

    if nxt == "EXECUTING" and task.tokens_used >= task.budget.max_tokens:
        raise PermissionError("预算已经耗尽，不能进入 EXECUTING")

    if task.status == "COMPLETED" and nxt != "CLOSED":
        raise PermissionError("COMPLETED 不能直接回到研发状态，应新建任务或正式归档")
