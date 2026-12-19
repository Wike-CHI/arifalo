import pytest

from muse_loop.gates import TransitionContext, check_transition_gates
from muse_loop.models import ActorRole, EngineeringTask, TaskBudget


def _task(**overrides) -> EngineeringTask:
    payload = dict(
        id="LOOP-DEMO",
        title="演示",
        description="",
        source="human",
        priority="P1",
        requirement_ids=("FR-LOOP",),
        acceptance_criteria=("测试通过",),
        dependencies=(),
        status="TESTING",
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=3),
        repair_attempts=0,
        version=3,
        lease_owner="worker-1",
        current_commit_sha="aaa111",
        tokens_used=0,
    )
    payload.update(overrides)
    return EngineeringTask(**payload)


def test_cannot_enter_verifying_without_test_evidence():
    ctx = TransitionContext(role=ActorRole.SCHEDULER, has_test_evidence=False)
    with pytest.raises(PermissionError, match="测试"):
        check_transition_gates(_task(status="TESTING"), "VERIFYING", ctx)


def test_cannot_complete_without_independent_pass():
    ctx = TransitionContext(
        role=ActorRole.VERIFICATION_AGENT,
        has_test_evidence=True,
        verification_verdict=None,
        verified_commit_sha=None,
    )
    with pytest.raises(PermissionError, match="验收"):
        check_transition_gates(_task(status="VERIFYING"), "COMPLETED", ctx)


def test_cannot_complete_when_commit_sha_drifted():
    ctx = TransitionContext(
        role=ActorRole.SCHEDULER,
        has_test_evidence=True,
        verification_verdict="PASS",
        verified_commit_sha="aaa111",
    )
    with pytest.raises(PermissionError, match="提交"):
        check_transition_gates(
            _task(status="VERIFYING", current_commit_sha="bbb222"),
            "COMPLETED",
            ctx,
        )


def test_coding_agent_cannot_mark_completed():
    ctx = TransitionContext(
        role=ActorRole.CODING_AGENT,
        has_test_evidence=True,
        verification_verdict="PASS",
        verified_commit_sha="aaa111",
    )
    with pytest.raises(PermissionError, match="Coding Agent"):
        check_transition_gates(_task(status="VERIFYING"), "COMPLETED", ctx)


def test_coding_agent_cannot_release_blocked():
    ctx = TransitionContext(role=ActorRole.CODING_AGENT)
    with pytest.raises(PermissionError, match="BLOCKED"):
        check_transition_gates(_task(status="BLOCKED"), "READY", ctx)


def test_human_can_release_blocked():
    ctx = TransitionContext(role=ActorRole.HUMAN)
    check_transition_gates(_task(status="BLOCKED"), "READY", ctx)


def test_exhausted_budget_cannot_enter_executing():
    ctx = TransitionContext(role=ActorRole.SCHEDULER)
    with pytest.raises(PermissionError, match="预算"):
        check_transition_gates(
            _task(status="PLANNING", tokens_used=1000),
            "EXECUTING",
            ctx,
        )


def test_scheduler_can_complete_when_evidence_matches():
    ctx = TransitionContext(
        role=ActorRole.SCHEDULER,
        has_test_evidence=True,
        verification_verdict="PASS",
        verified_commit_sha="aaa111",
    )
    check_transition_gates(_task(status="VERIFYING"), "COMPLETED", ctx)
