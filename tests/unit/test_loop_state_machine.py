import pytest

from muse_loop.state_machine import TRANSITIONS, can_transition, require_transition


def test_v02_states_cover_the_full_lifecycle():
    assert set(TRANSITIONS) == {
        "BACKLOG",
        "READY",
        "PLANNING",
        "EXECUTING",
        "TESTING",
        "VERIFYING",
        "REPAIRING",
        "BLOCKED",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
        "CLOSED",
    }


def test_happy_path_follows_v02_order():
    path = ["BACKLOG", "READY", "PLANNING", "EXECUTING", "TESTING", "VERIFYING", "COMPLETED", "CLOSED"]
    for current, nxt in zip(path, path[1:]):
        assert can_transition(current, nxt)
        require_transition(current, nxt)


def test_illegal_jump_from_backlog_to_completed_is_rejected():
    assert not can_transition("BACKLOG", "COMPLETED")
    with pytest.raises(ValueError, match="BACKLOG"):
        require_transition("BACKLOG", "COMPLETED")


def test_completed_cannot_return_to_executing():
    with pytest.raises(ValueError):
        require_transition("COMPLETED", "EXECUTING")


def test_cancelled_and_closed_are_terminal():
    assert TRANSITIONS["CANCELLED"] == frozenset()
    assert TRANSITIONS["CLOSED"] == frozenset()
    with pytest.raises(ValueError):
        require_transition("CANCELLED", "READY")


def test_failed_can_only_be_reopened_to_ready():
    assert can_transition("FAILED", "READY")
    assert not can_transition("FAILED", "PLANNING")
