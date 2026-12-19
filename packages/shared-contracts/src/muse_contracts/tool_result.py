"""音乐工具的统一返回协议。

置信度只能由算法或经过校准的评价填写。调用方不得在没有测量时编造 confidence。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EvidenceRef:
    """指向一次工具调用所依据的材料。"""

    kind: str
    uri: str

    def __post_init__(self) -> None:
        if not self.kind.strip() or not self.uri.strip():
            raise ValueError("证据需要 kind 和 uri")


@dataclass(frozen=True)
class ToolError:
    code: str
    message: str
    retryable: bool


@dataclass(frozen=True)
class ToolResult:
    invocation_id: str
    status: str
    evidence: tuple[EvidenceRef, ...]
    warnings: tuple[str, ...] = ()
    duration_ms: int = 0
    data: dict[str, Any] | None = None
    confidence: float | None = None
    cost: float | None = None
    error: ToolError | None = None

    def __post_init__(self) -> None:
        if not self.invocation_id.strip():
            raise ValueError("invocation_id 不能为空")
        if self.status not in {"success", "failed", "partial"}:
            raise ValueError("status 只能是 success、failed 或 partial")
        if self.status == "success" and not self.evidence:
            raise ValueError("成功结果必须带证据")
        if self.status == "failed" and self.error is None:
            raise ValueError("失败结果必须带 error")
        if self.duration_ms < 0:
            raise ValueError("duration_ms 不能为负")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence 必须在 0 到 1 之间")
        if self.cost is not None and self.cost < 0:
            raise ValueError("cost 不能为负")

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "invocationId": self.invocation_id,
            "status": self.status,
            "evidence": [{"kind": item.kind, "uri": item.uri} for item in self.evidence],
            "warnings": list(self.warnings),
            "durationMs": self.duration_ms,
        }
        if self.data is not None:
            payload["data"] = self.data
        if self.confidence is not None:
            payload["confidence"] = self.confidence
        if self.cost is not None:
            payload["cost"] = self.cost
        if self.error is not None:
            payload["error"] = {
                "code": self.error.code,
                "message": self.error.message,
                "retryable": self.error.retryable,
            }
        return payload
