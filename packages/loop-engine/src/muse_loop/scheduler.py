"""按依赖、优先级、租约和版本号领取任务。"""

from __future__ import annotations

from muse_loop.models import ActorRole, EngineeringTask
from muse_loop.postgres import ClaimError, PostgresTaskStore


class Scheduler:
    def __init__(self, store: PostgresTaskStore, *, lease_seconds: int = 120) -> None:
        self.store = store
        self.lease_seconds = lease_seconds

    def claim_next(self, worker_id: str) -> EngineeringTask | None:
        for task in self.store.list_ready_tasks():
            claimed = self._try_claim(task, worker_id)
            if claimed is not None:
                return claimed
        return None

    def claim(self, task_id: str, worker_id: str) -> EngineeringTask | None:
        task = self.store.get_task(task_id)
        if task.status != "READY":
            return None
        return self._try_claim(task, worker_id)

    def _try_claim(self, task: EngineeringTask, worker_id: str) -> EngineeringTask | None:
        if not self.store.dependencies_satisfied(task):
            return None
        try:
            claimed = self.store.claim_task(
                task.id,
                worker_id=worker_id,
                expected_version=task.version,
                lease_seconds=self.lease_seconds,
            )
        except ClaimError:
            return None
        return self.store.transition(
            claimed.id,
            "PLANNING",
            role=ActorRole.SCHEDULER,
            expected_version=claimed.version,
            note=f"worker {worker_id} 已领取",
        )
