"""产品与研发共用的数据契约。"""

from muse_contracts.task_machine import TaskState, transition
from muse_contracts.tool_result import EvidenceRef, ToolError, ToolResult

__all__ = [
    "EvidenceRef",
    "TaskState",
    "ToolError",
    "ToolResult",
    "transition",
]
