"""在任务工作区执行真实测试命令，并留下可核对的输出。"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from muse_loop.models import TestRunResult
from muse_loop.workspace import current_commit_sha


class TestRunner:
    def run(
        self,
        *,
        workspace: str,
        command: list[str] | tuple[str, ...],
        commit_sha: str | None = None,
        timeout_seconds: int = 120,
    ) -> TestRunResult:
        path = Path(workspace)
        actual_sha = current_commit_sha(path)
        if commit_sha and commit_sha != actual_sha:
            return TestRunResult(
                command=tuple(command),
                exit_code=2,
                stdout="",
                stderr=f"工作区提交 {actual_sha} 与待测提交 {commit_sha} 不一致",
                commit_sha=actual_sha,
                passed=False,
            )
        started = time.monotonic()
        completed = subprocess.run(
            list(command),
            cwd=path,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        duration_ms = int((time.monotonic() - started) * 1000)
        return TestRunResult(
            command=tuple(command),
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            commit_sha=actual_sha,
            passed=completed.returncode == 0,
            duration_ms=duration_ms,
        )
