from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_adrs_stay_proposed():
    files = sorted((ROOT / "docs" / "adr").glob("ADR-*.md"))
    assert [path.name for path in files] == [f"ADR-{index:04d}.md" for index in range(1, 10)]
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "状态：Proposed" in text
        for line in text.splitlines():
            assert line.strip() != "状态：Accepted"


def test_loop_and_policy_keep_the_safety_switches():
    loop = yaml.safe_load((ROOT / "engineering" / "loop.yaml").read_text(encoding="utf-8"))
    policy = yaml.safe_load((ROOT / "engineering" / "policies.yaml").read_text(encoding="utf-8"))
    assert loop["verification"]["allow_mock_as_final_evidence"] is False
    assert loop["verification"]["require_evidence"] is True
    assert loop["budgets"]["max_repair_attempts"] == 3
    assert loop["permissions"]["paid_services"] == "approval_required"
    assert policy["adr"]["agent_may_mark_accepted"] is False
    assert policy["audio"]["synthetic_result_counts_as_human_verification"] is False
    assert "Wike-CHI/music-agent" in policy["repositories"]["do_not_modify"]
    assert policy["verification"]["coding_agent_may_edit_acceptance"] is False
    assert policy["verification"]["stale_commit_verification_is_invalid"] is True
    assert policy["loop"]["blocked_release_requires_human"] is True
    assert loop["gates"]["completed_requires_matching_commit_sha"] is True


def test_chat_transcript_was_not_committed():
    banned = []
    for path in ROOT.rglob("*"):
        if ".venv" in path.parts or "egg-info" in path.parts or ".git" in path.parts:
            continue
        name = path.name.lower()
        if "chatgpt" in name or "conversation" in name:
            banned.append(path)
    assert banned == []


def test_loop_tasks_are_separate_from_muse_tasks():
    loop_files = sorted((ROOT / "engineering" / "tasks").glob("LOOP-*.md"))
    muse_files = sorted((ROOT / "engineering" / "tasks").glob("MUSE-*.md"))
    assert [path.name for path in loop_files] == [f"LOOP-{index:03d}.md" for index in range(1, 22)]
    assert [path.name for path in muse_files] == [f"MUSE-{index:03d}.md" for index in range(1, 11)]
    text = (ROOT / "docs" / "LOOP_ENGINEERING.md").read_text(encoding="utf-8")
    assert "V0.2" in text
    assert "verifiedCommitSha" in text


def test_example_midi_files_are_present():
    examples = sorted((ROOT / "evaluations" / "audio" / "examples").glob("*.mid"))
    assert len(examples) >= 10
    for path in examples:
        assert path.read_bytes()[:4] == b"MThd"
        assert path.stat().st_size > 32
