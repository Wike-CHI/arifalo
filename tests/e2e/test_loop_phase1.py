from pathlib import Path

import pytest

from muse_loop.controller import LoopController
from muse_loop.local_adapter import LocalCodingAdapter
from muse_loop.models import ActorRole, TaskBudget
from muse_loop.postgres import PostgresTaskStore
from muse_loop.workspace import commit_all, current_commit_sha, init_workspace_repo


POSITIVE_IMPL = """
from pathlib import Path
Path("src/calc.py").write_text("def add(a, b):\\n    return a + b\\n", encoding="utf-8")
"""

NEGATIVE_IMPL = """
from pathlib import Path
Path("src/calc.py").write_text("def add(a, b):\\n    return a - b\\n", encoding="utf-8")
"""

TEST_FILE = """
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.calc import add

def test_add():
    assert add(1, 2) == 3
"""


def _seed_workspace(root: Path, implementation: str) -> Path:
    workspace = root / "workspace"
    init_workspace_repo(
        workspace,
        {
            "src/__init__.py": "",
            "src/calc.py": "# 尚未实现 add\n",
            "tests/test_calc.py": TEST_FILE,
            "implement.py": implementation,
        },
    )
    return workspace


def _controller(store: PostgresTaskStore, implementation: str) -> LoopController:
    return LoopController(
        store=store,
        adapter=LocalCodingAdapter(implementation_command=["python", "implement.py"]),
    )


def test_positive_closed_loop_reaches_completed(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, POSITIVE_IMPL)
    controller = _controller(store, POSITIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-OK",
        title="实现 add",
        description="在独立工作区补上加法函数",
        acceptance_criteria=["测试通过", "文件存在:src/calc.py"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    result = controller.run_task(task.id, worker_id="worker-e2e")
    loaded = store.get_task(task.id)
    assert result.status == "COMPLETED"
    assert loaded.status == "COMPLETED"
    evidence = store.list_evidence(task.id)
    kinds = {item.kind for item in evidence}
    assert "execution" in kinds
    assert "test" in kinds
    reports = store.list_verifications(task.id)
    assert reports[-1].verdict == "PASS"
    assert reports[-1].verified_commit_sha == loaded.current_commit_sha
    events = [item["event_type"] for item in store.list_events(task.id)]
    assert "task.completed" in events
    assert "def add" in (workspace / "src" / "calc.py").read_text(encoding="utf-8")


def test_failing_tests_cannot_be_marked_completed(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, NEGATIVE_IMPL)
    controller = _controller(store, NEGATIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-FAIL",
        title="错误实现",
        description="故意写错 add",
        acceptance_criteria=["测试通过"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    result = controller.run_task(task.id, worker_id="worker-e2e")
    loaded = store.get_task(task.id)
    assert result.status != "COMPLETED"
    assert loaded.status != "COMPLETED"
    assert loaded.status in {"REPAIRING", "FAILED", "BLOCKED"}
    tests = [item for item in store.list_evidence(task.id) if item.kind == "test"]
    assert tests
    assert tests[-1].exit_code != 0


def test_illegal_transition_is_rejected(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, POSITIVE_IMPL)
    controller = _controller(store, POSITIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-ILLEGAL",
        title="非法跳转",
        description="",
        acceptance_criteria=["测试通过"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    with pytest.raises(ValueError):
        store.transition(task.id, "COMPLETED", role="scheduler", expected_version=task.version)
    assert store.get_task(task.id).status == "BACKLOG"


def test_missing_evidence_blocks_verifying_and_completed(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, POSITIVE_IMPL)
    controller = _controller(store, POSITIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-NOEV",
        title="缺少证据",
        description="",
        acceptance_criteria=["测试通过"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    store.transition(task.id, "READY", role=ActorRole.HUMAN, expected_version=1)
    claimed = store.claim_task(task.id, worker_id="worker-e2e", expected_version=2, lease_seconds=120)
    store.transition(task.id, "PLANNING", role=ActorRole.SCHEDULER, expected_version=claimed.version)
    planning = store.get_task(task.id)
    store.transition(task.id, "EXECUTING", role=ActorRole.SCHEDULER, expected_version=planning.version)
    executing = store.get_task(task.id)
    store.transition(task.id, "TESTING", role=ActorRole.SCHEDULER, expected_version=executing.version)
    testing = store.get_task(task.id)
    with pytest.raises(PermissionError, match="测试"):
        store.transition(task.id, "VERIFYING", role=ActorRole.SCHEDULER, expected_version=testing.version)
    assert store.get_task(task.id).status == "TESTING"


def test_commit_sha_drift_after_verification_blocks_completed(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, POSITIVE_IMPL)
    controller = _controller(store, POSITIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-DRIFT",
        title="验收后改代码",
        description="",
        acceptance_criteria=["测试通过"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    paused = controller.run_task(task.id, worker_id="worker-e2e", stop_before_complete=True)
    assert paused.status == "VERIFYING"
    report = store.list_verifications(task.id)[-1]
    assert report.verdict == "PASS"
    (workspace / "src" / "calc.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
    commit_all(workspace, "验收之后又改了代码")
    drifted = current_commit_sha(workspace)
    store.set_commit_sha(task.id, drifted)
    verifying = store.get_task(task.id)
    with pytest.raises(PermissionError, match="提交"):
        store.transition(
            task.id,
            "COMPLETED",
            role=ActorRole.SCHEDULER,
            expected_version=verifying.version,
        )
    assert store.get_task(task.id).status == "VERIFYING"
    assert store.get_task(task.id).current_commit_sha == drifted
    assert report.verified_commit_sha != drifted


def test_coding_agent_cannot_unblock(store: PostgresTaskStore, tmp_path: Path):
    workspace = _seed_workspace(tmp_path, POSITIVE_IMPL)
    controller = _controller(store, POSITIVE_IMPL)
    task = controller.create_task(
        task_id="LOOP-E2E-BLOCK",
        title="阻塞",
        description="",
        acceptance_criteria=["测试通过"],
        workspace_path=str(workspace),
        test_command=["python", "-m", "pytest", "tests/test_calc.py", "-q"],
        budget=TaskBudget(max_tokens=1000, max_duration_seconds=60, max_retries=1),
    )
    store.transition(task.id, "READY", role=ActorRole.HUMAN, expected_version=1)
    store.transition(task.id, "PLANNING", role=ActorRole.SCHEDULER, expected_version=2)
    store.transition(task.id, "BLOCKED", role=ActorRole.SCHEDULER, expected_version=3)
    blocked = store.get_task(task.id)
    with pytest.raises(PermissionError, match="BLOCKED"):
        store.transition(
            task.id,
            "READY",
            role=ActorRole.CODING_AGENT,
            expected_version=blocked.version,
        )
    store.transition(
        task.id,
        "READY",
        role=ActorRole.HUMAN,
        expected_version=blocked.version,
    )
    assert store.get_task(task.id).status == "READY"
