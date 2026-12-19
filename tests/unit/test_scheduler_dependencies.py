from muse_loop.models import TaskBudget
from muse_loop.postgres import PostgresTaskStore
from muse_loop.scheduler import Scheduler


def test_scheduler_skips_task_whose_dependency_is_unfinished(store: PostgresTaskStore):
    budget = TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1)
    store.create_task(
        task_id="LOOP-DEP-A",
        title="前置",
        description="",
        source="human",
        priority="P1",
        requirement_ids=[],
        acceptance_criteria=["完成"],
        budget=budget,
        test_command=["python", "-c", "print(1)"],
    )
    store.create_task(
        task_id="LOOP-DEP-B",
        title="后置",
        description="",
        source="human",
        priority="P0",
        requirement_ids=[],
        acceptance_criteria=["完成"],
        budget=budget,
        test_command=["python", "-c", "print(1)"],
        dependencies=["LOOP-DEP-A"],
    )
    store.transition("LOOP-DEP-A", "READY", role="human", expected_version=1)
    store.transition("LOOP-DEP-B", "READY", role="human", expected_version=1)
    scheduler = Scheduler(store)
    claimed = scheduler.claim_next("worker-dep")
    assert claimed is not None
    assert claimed.id == "LOOP-DEP-A"
    assert scheduler.claim_next("worker-dep-2") is None
