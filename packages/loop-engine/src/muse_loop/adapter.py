"""Coding Agent 统一接口。后续 Codex / Kimi Code 等按这个契约接入。"""

from __future__ import annotations

from typing import Protocol

from muse_loop.models import EngineeringContext, EngineeringTask, ExecutionBudget, ExecutionResult


class CodingAgentAdapter(Protocol):
    name: str

    def execute(
        self,
        *,
        task: EngineeringTask,
        workspace: str,
        context: EngineeringContext,
        budget: ExecutionBudget,
    ) -> ExecutionResult: ...

    def cancel(self, run_id: str) -> None: ...

    def get_status(self, run_id: str) -> str: ...
