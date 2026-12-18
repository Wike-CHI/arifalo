import pytest

from muse_contracts.tool_result import EvidenceRef, ToolError, ToolResult


def test_success_requires_evidence():
    with pytest.raises(ValueError):
        ToolResult(invocation_id="a", status="success", evidence=())


def test_confidence_must_come_from_a_unit_interval():
    evidence = (EvidenceRef("audio", "memory://clip"),)
    with pytest.raises(ValueError):
        ToolResult(invocation_id="a", status="success", evidence=evidence, confidence=1.2)
    result = ToolResult(
        invocation_id="a",
        status="partial",
        evidence=evidence,
        confidence=0.42,
        warnings=("低置信度",),
        duration_ms=30,
    )
    assert result.to_dict()["confidence"] == 0.42


def test_failure_requires_error():
    with pytest.raises(ValueError):
        ToolResult(invocation_id="a", status="failed", evidence=())
    result = ToolResult(
        invocation_id="a",
        status="failed",
        evidence=(),
        error=ToolError("pitch_failed", "没有检测到稳定音高", True),
        duration_ms=12,
    )
    assert result.to_dict()["error"]["retryable"] is True
