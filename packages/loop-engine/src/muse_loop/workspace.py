"""任务工作区的 Git 辅助函数。"""

from __future__ import annotations

import subprocess
from pathlib import Path


def _git(workspace: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=workspace,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def init_workspace_repo(workspace: Path, files: dict[str, str]) -> Path:
    workspace.mkdir(parents=True, exist_ok=True)
    for relative, content in files.items():
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(workspace, "init")
    _git(workspace, "config", "user.email", "loop-engine@muse.local")
    _git(workspace, "config", "user.name", "Muse Loop Engine")
    _git(workspace, "add", "-A")
    _git(workspace, "commit", "-m", "初始化任务工作区")
    return workspace


def current_commit_sha(workspace: Path | str) -> str:
    return _git(Path(workspace), "rev-parse", "HEAD")


def changed_files_since(workspace: Path | str, base_sha: str) -> tuple[str, ...]:
    output = _git(Path(workspace), "diff", "--name-only", base_sha, "HEAD")
    if not output:
        return ()
    return tuple(line for line in output.splitlines() if line)


def commit_all(workspace: Path | str, message: str) -> str:
    path = Path(workspace)
    _git(path, "add", "-A")
    status = _git(path, "status", "--porcelain")
    if status:
        _git(path, "commit", "-m", message)
    return current_commit_sha(path)
