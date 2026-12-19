from pathlib import Path

from muse_loop.test_runner import TestRunner
from muse_loop.workspace import current_commit_sha, init_workspace_repo


def test_runner_records_real_command_output_and_commit(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(
        workspace,
        {
            "ok.py": "print('loop-ok')\n",
        },
    )
    sha = current_commit_sha(workspace)
    result = TestRunner().run(
        workspace=str(workspace),
        command=["python", "ok.py"],
        commit_sha=sha,
    )
    assert result.passed is True
    assert result.exit_code == 0
    assert result.command == ("python", "ok.py")
    assert "loop-ok" in result.stdout
    assert result.commit_sha == sha
    assert result.evidence_kind == "real_command"


def test_runner_captures_failure(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(workspace, {"fail.py": "raise SystemExit(2)\n"})
    sha = current_commit_sha(workspace)
    result = TestRunner().run(
        workspace=str(workspace),
        command=["python", "fail.py"],
        commit_sha=sha,
    )
    assert result.passed is False
    assert result.exit_code == 2
