"""在独立工作区里真正改代码并提交的本地适配器。"""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from muse_loop.models import (
    EngineeringContext,
    EngineeringTask,
    ExecutionBudget,
    ExecutionResult,
    ExecutionUsage,
)
from muse_loop.workspace import changed_files_since, commit_all, current_commit_sha


class LocalCodingAdapter:
    name = "local-workspace"

    def __init__(self, implementation_command: list[str] | tuple[str, ...]) -> None:
        self.implementation_command = list(implementation_command)
        self._runs: dict[str, str] = {}
        self._cancelled: set[str] = set()

    def execute(
        self,
        *,
        task: EngineeringTask,
        workspace: str,
        context: EngineeringContext,
        budget: ExecutionBudget,
    ) -> ExecutionResult:
        run_id = str(uuid.uuid4())
        self._runs[run_id] = "running"
        if run_id in self._cancelled:
            self._runs[run_id] = "interrupted"
            return ExecutionResult(
                run_id=run_id,
                status="interrupted",
                changed_files=(),
                artifacts=(),
                usage=ExecutionUsage(),
            )

        path = Path(workspace)
        before = current_commit_sha(path)
        try:
            completed = subprocess.run(
                self.implementation_command,
                cwd=path,
                capture_output=True,
                text=True,
                timeout=budget.max_duration_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            self._runs[run_id] = "interrupted"
            return ExecutionResult(
                run_id=run_id,
                status="interrupted",
                changed_files=(),
                artifacts=(),
                usage=ExecutionUsage(),
                stdout=exc.stdout or "",
                stderr=exc.stderr or "执行超时",
            )

        if run_id in self._cancelled:
            self._runs[run_id] = "interrupted"
            return ExecutionResult(
                run_id=run_id,
                status="interrupted",
                changed_files=(),
                artifacts=(),
                usage=ExecutionUsage(),
                stdout=completed.stdout,
                stderr=completed.stderr,
                exit_code=completed.returncode,
            )

        if completed.returncode != 0:
            self._runs[run_id] = "failed"
            return ExecutionResult(
                run_id=run_id,
                status="failed",
                changed_files=(),
                artifacts=(),
                usage=ExecutionUsage(),
                stdout=completed.stdout,
                stderr=completed.stderr,
                exit_code=completed.returncode,
            )

        sha = commit_all(path, f"{task.id}: {context.summary or task.title}")
        files = changed_files_since(path, before)
        self._runs[run_id] = "success"
        return ExecutionResult(
            run_id=run_id,
            status="success",
            changed_files=files,
            artifacts=(),
            usage=ExecutionUsage(),
            commit_sha=sha,
            stdout=completed.stdout,
            stderr=completed.stderr,
            exit_code=completed.returncode,
        )

    def cancel(self, run_id: str) -> None:
        self._cancelled.add(run_id)
        if run_id in self._runs and self._runs[run_id] == "running":
            self._runs[run_id] = "interrupted"

    def get_status(self, run_id: str) -> str:
        return self._runs.get(run_id, "unknown")
