from muse_contracts.task_machine import TaskState, transition
import pytest


def test_happy_path_reaches_completed():
    state = TaskState("MUSE-001", "pending")
    for nxt in ("planning", "implementing", "testing", "verifying", "completed"):
        state = transition(state, nxt)
    assert state.state == "completed"
    assert state.repair_attempts == 0


def test_repair_increments_and_can_block():
    state = TaskState("MUSE-004", "pending")
    state = transition(state, "planning")
    state = transition(state, "implementing")
    state = transition(state, "testing")
    state = transition(state, "repairing", note="测试失败")
    assert state.repair_attempts == 1
    state = transition(state, "blocked", note="需要人工决策")
    assert state.state == "blocked"
    assert state.note == "需要人工决策"


def test_illegal_jump_is_rejected():
    state = TaskState("MUSE-001", "pending")
    with pytest.raises(ValueError):
        transition(state, "completed")


def test_round_trip_dict():
    state = TaskState("MUSE-002", "planning", repair_attempts=2, note="等待")
    restored = TaskState.from_dict(state.to_dict())
    assert restored == state
