"""研发任务状态机。

状态必须能序列化。会话上下文消失后，仍要能从这份记录恢复。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


ALLOWED = {
    "pending": {"planning"},
    "planning": {"implementing", "blocked"},
    "implementing": {"testing"},
    "testing": {"verifying", "repairing"},
    "verifying": {"completed", "repairing"},
    "repairing": {"testing", "blocked"},
    "blocked": {"planning"},
    "completed": set(),
}


@dataclass(frozen=True)
class TaskState:
    task_id: str
    state: str
    repair_attempts: int = 0
    note: str = ""

    def __post_init__(self) -> None:
        if self.state not in ALLOWED:
            raise ValueError(f"未知状态: {self.state}")
        if self.repair_attempts < 0:
            raise ValueError("repair_attempts 不能为负")

    def to_dict(self) -> dict[str, Any]:
        return {
            "taskId": self.task_id,
            "state": self.state,
            "repairAttempts": self.repair_attempts,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TaskState":
        return cls(
            task_id=str(payload["taskId"]),
            state=str(payload["state"]),
            repair_attempts=int(payload.get("repairAttempts", 0)),
            note=str(payload.get("note", "")),
        )


def transition(current: TaskState, new_state: str, *, note: str = "") -> TaskState:
    """进入新状态。不允许的跳转会抛出 ValueError，不会静默成功。"""

    if new_state not in ALLOWED[current.state]:
        allowed = ", ".join(sorted(ALLOWED[current.state])) or "无"
        raise ValueError(f"{current.state} 不能进入 {new_state}，允许: {allowed}")
    attempts = current.repair_attempts
    if new_state == "repairing":
        attempts += 1
    return TaskState(
        task_id=current.task_id,
        state=new_state,
        repair_attempts=attempts,
        note=note or current.note,
    )
