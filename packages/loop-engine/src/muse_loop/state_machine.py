"""V0.2 研发任务状态机。非法转移一律拒绝。"""

from __future__ import annotations

TRANSITIONS: dict[str, frozenset[str]] = {
    "BACKLOG": frozenset({"READY", "CANCELLED"}),
    "READY": frozenset({"PLANNING", "CANCELLED"}),
    "PLANNING": frozenset({"EXECUTING", "BLOCKED"}),
    "EXECUTING": frozenset({"TESTING", "FAILED", "BLOCKED"}),
    "TESTING": frozenset({"VERIFYING", "REPAIRING", "FAILED"}),
    "VERIFYING": frozenset({"COMPLETED", "REPAIRING", "BLOCKED"}),
    "REPAIRING": frozenset({"TESTING", "BLOCKED", "FAILED"}),
    "BLOCKED": frozenset({"READY", "PLANNING", "CANCELLED"}),
    "COMPLETED": frozenset({"CLOSED"}),
    "FAILED": frozenset({"READY"}),
    "CLOSED": frozenset(),
    "CANCELLED": frozenset(),
}


def can_transition(current: str, nxt: str) -> bool:
    return nxt in TRANSITIONS.get(current, frozenset())


def require_transition(current: str, nxt: str) -> None:
    if current not in TRANSITIONS:
        raise ValueError(f"未知状态: {current}")
    if nxt not in TRANSITIONS:
        raise ValueError(f"未知状态: {nxt}")
    if not can_transition(current, nxt):
        allowed = ", ".join(sorted(TRANSITIONS[current])) or "无"
        raise ValueError(f"{current} 不能进入 {nxt}，允许: {allowed}")
