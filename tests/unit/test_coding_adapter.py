from pathlib import Path

from muse_loop.local_adapter import LocalCodingAdapter
from muse_loop.models import EngineeringContext, EngineeringTask, ExecutionBudget, TaskBudget
from muse_loop.workspace import init_workspace_repo


def _task() -> EngineeringTask:
    return EngineeringTask(
        id="LOOP-ADAPTER",
        title="改代码",
        description="",
        source="human",
        priority="P1",
        requirement_ids=("REQ",),
        acceptance_criteria=("写出 add",),
        dependencies=(),
        status="EXECUTING",
        budget=TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1),
        repair_attempts=0,
        version=1,
    )


def test_local_adapter_modifies_files_and_commits(tmp_path: Path):
    workspace = tmp_path / "workspace"
    init_workspace_repo(
        workspace,
        {
            "src/calc.py": "# 空文件\n",
            "implement.py": (
                "from pathlib import Path\n"
                "Path('src/calc.py').write_text('def add(a, b):\\n    return a + b\\n', encoding='utf-8')\n"
            ),
        },
    )
    adapter = LocalCodingAdapter(implementation_command=["python", "implement.py"])
    result = adapter.execute(
        task=_task(),
        workspace=str(workspace),
        context=EngineeringContext(summary="补上 add"),
        budget=ExecutionBudget(max_tokens=100, max_duration_seconds=30),
    )
    assert result.status == "success"
    assert "src/calc.py" in result.changed_files
    assert result.commit_sha
    assert "def add" in (workspace / "src" / "calc.py").read_text(encoding="utf-8")
    assert adapter.get_status(result.run_id) == "success"


def test_local_adapter_cancel_marks_interrupted(tmp_path: Path):
    workspace = tmp_path / "workspace"
    init_workspace_repo(workspace, {"README.md": "demo\n"})
    adapter = LocalCodingAdapter(implementation_command=["python", "-c", "import time; time.sleep(5)"])
    adapter.cancel("missing-run")
    # 取消一个尚未开始的 run 不应让适配器崩溃。
    assert adapter.get_status("missing-run") == "unknown"
