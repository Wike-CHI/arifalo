from pathlib import Path

from muse_loop.models import EvidenceRecord, VerificationInput
from muse_loop.test_runner import TestRunner
from muse_loop.verification import IndependentVerificationGate
from muse_loop.workspace import current_commit_sha, init_workspace_repo


def test_gate_passes_only_with_real_test_evidence(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(
        workspace,
        {
            "check.py": "print('verified')\n",
        },
    )
    sha = current_commit_sha(workspace)
    test_result = TestRunner().run(
        workspace=str(workspace),
        command=["python", "check.py"],
        commit_sha=sha,
    )
    evidence = EvidenceRecord.from_test_result("LOOP-V", test_result)
    report = IndependentVerificationGate().verify(
        VerificationInput(
            task_id="LOOP-V",
            requirement_ids=("REQ",),
            acceptance_criteria=("测试通过",),
            commit_sha=sha,
            changed_files=("check.py",),
            test_artifacts=(evidence,),
            workspace=str(workspace),
            test_command=("python", "check.py"),
        )
    )
    assert report.verdict == "PASS"
    assert report.verified_commit_sha == sha


def test_gate_blocks_when_evidence_is_missing(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(workspace, {"check.py": "print('verified')\n"})
    sha = current_commit_sha(workspace)
    report = IndependentVerificationGate().verify(
        VerificationInput(
            task_id="LOOP-V",
            requirement_ids=("REQ",),
            acceptance_criteria=("测试通过",),
            commit_sha=sha,
            changed_files=(),
            test_artifacts=(),
            workspace=str(workspace),
            test_command=("python", "check.py"),
        )
    )
    assert report.verdict == "BLOCKED"


def test_gate_rejects_mock_or_self_report_evidence(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(workspace, {"check.py": "print('verified')\n"})
    sha = current_commit_sha(workspace)
    fake = EvidenceRecord(
        task_id="LOOP-V",
        kind="mock",
        command=("python", "check.py"),
        exit_code=0,
        stdout="passed",
        stderr="",
        commit_sha=sha,
        source="coding_agent_self_report",
    )
    report = IndependentVerificationGate().verify(
        VerificationInput(
            task_id="LOOP-V",
            requirement_ids=("REQ",),
            acceptance_criteria=("测试通过",),
            commit_sha=sha,
            changed_files=(),
            test_artifacts=(fake,),
            workspace=str(workspace),
            test_command=("python", "check.py"),
        )
    )
    assert report.verdict == "FAIL"


def test_gate_fails_when_commit_sha_does_not_match_workspace(tmp_path: Path):
    workspace = tmp_path / "ws"
    init_workspace_repo(workspace, {"check.py": "print('verified')\n"})
    sha = current_commit_sha(workspace)
    test_result = TestRunner().run(
        workspace=str(workspace),
        command=["python", "check.py"],
        commit_sha=sha,
    )
    evidence = EvidenceRecord.from_test_result("LOOP-V", test_result)
    report = IndependentVerificationGate().verify(
        VerificationInput(
            task_id="LOOP-V",
            requirement_ids=("REQ",),
            acceptance_criteria=("测试通过",),
            commit_sha="0" * 40,
            changed_files=(),
            test_artifacts=(evidence,),
            workspace=str(workspace),
            test_command=("python", "check.py"),
        )
    )
    assert report.verdict == "FAIL"
    assert report.verified_commit_sha != "0" * 40 or report.verdict != "PASS"
