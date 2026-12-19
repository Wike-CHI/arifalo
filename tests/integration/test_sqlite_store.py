import sqlite3
import threading
from pathlib import Path

import pytest

from muse_loop.models import TaskBudget
from muse_loop.sqlite import SqliteTaskStore


CORE_TABLES = (
    "engineering_tasks",
    "task_dependencies",
    "agent_runs",
    "task_checkpoints",
    "task_events",
    "verification_reports",
    "failure_records",
    "evidence_artifacts",
    "feedback_records",
    "product_metrics",
    "budget_ledger",
    "approval_requests",
)


def test_sqlite_is_the_real_backend(store: SqliteTaskStore, database_url: str):
    assert Path(database_url).is_file()
    with sqlite3.connect(database_url) as conn:
        version = conn.execute("SELECT sqlite_version()").fetchone()[0]
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert version
    for name in CORE_TABLES:
        assert name in tables


def test_task_round_trip_survives_reconnect(store: SqliteTaskStore, database_url: str):
    created = store.create_task(
        task_id="LOOP-STORE-1",
        title="持久化",
        description="写入后再读出",
        source="human",
        priority="P1",
        requirement_ids=["REQ-1"],
        acceptance_criteria=["能读回"],
        budget=TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1),
        test_command=["python", "-m", "pytest", "-q"],
    )
    assert created.status == "BACKLOG"
    other = SqliteTaskStore(database_url)
    loaded = other.get_task("LOOP-STORE-1")
    assert loaded.title == "持久化"
    assert loaded.requirement_ids == ("REQ-1",)
    events = other.list_events("LOOP-STORE-1")
    assert events[0]["event_type"] == "task.created"


def test_task_events_are_append_only(store: SqliteTaskStore, database_url: str):
    store.create_task(
        task_id="LOOP-STORE-2",
        title="事件",
        description="",
        source="ci",
        priority="P2",
        requirement_ids=[],
        acceptance_criteria=["事件不能改"],
        budget=TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1),
        test_command=["python", "-c", "print(1)"],
    )
    store.append_event("LOOP-STORE-2", "task.planned", {"ok": True})
    events = store.list_events("LOOP-STORE-2")
    assert [item["event_version"] for item in events] == [1, 2]
    with sqlite3.connect(database_url) as conn:
        with pytest.raises(Exception, match="只追加"):
            conn.execute(
                "UPDATE task_events SET event_type = 'tampered' WHERE task_id = ?",
                ("LOOP-STORE-2",),
            )
            conn.commit()
        conn.rollback()
        with pytest.raises(Exception, match="只追加"):
            conn.execute("DELETE FROM task_events WHERE task_id = ?", ("LOOP-STORE-2",))
            conn.commit()


def test_claim_uses_lease_and_optimistic_lock(store: SqliteTaskStore):
    store.create_task(
        task_id="LOOP-STORE-3",
        title="领取",
        description="",
        source="human",
        priority="P0",
        requirement_ids=[],
        acceptance_criteria=["只能被一个 worker 领走"],
        budget=TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1),
        test_command=["python", "-c", "print(1)"],
    )
    store.transition("LOOP-STORE-3", "READY", role="human", expected_version=1)
    ready = store.get_task("LOOP-STORE-3")
    claimed = store.claim_task(
        "LOOP-STORE-3",
        worker_id="worker-a",
        expected_version=ready.version,
        lease_seconds=120,
    )
    assert claimed.lease_owner == "worker-a"
    assert claimed.version == ready.version + 1
    with pytest.raises(Exception):
        store.claim_task(
            "LOOP-STORE-3",
            worker_id="worker-b",
            expected_version=ready.version,
            lease_seconds=120,
        )


def test_two_workers_cannot_claim_the_same_ready_task(store: SqliteTaskStore, database_url: str):
    store.create_task(
        task_id="LOOP-STORE-4",
        title="并发领取",
        description="",
        source="human",
        priority="P0",
        requirement_ids=[],
        acceptance_criteria=["互斥"],
        budget=TaskBudget(max_tokens=100, max_duration_seconds=30, max_retries=1),
        test_command=["python", "-c", "print(1)"],
    )
    store.transition("LOOP-STORE-4", "READY", role="human", expected_version=1)
    version = store.get_task("LOOP-STORE-4").version
    results: list[str] = []
    errors: list[str] = []

    def worker(name: str) -> None:
        local = SqliteTaskStore(database_url)
        try:
            claimed = local.claim_task(
                "LOOP-STORE-4",
                worker_id=name,
                expected_version=version,
                lease_seconds=120,
            )
            results.append(claimed.lease_owner or "")
        except Exception as exc:  # noqa: BLE001 - 并发失败本身就是断言对象
            errors.append(str(exc))

    threads = [threading.Thread(target=worker, args=(f"worker-{index}",)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == 1
    assert len(errors) == 1
    assert store.get_task("LOOP-STORE-4").lease_owner == results[0]
