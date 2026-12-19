from pathlib import Path

import pytest

from muse_loop.sqlite import SqliteTaskStore


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    return str(tmp_path / "muse_loop.sqlite")


@pytest.fixture
def store(database_url: str) -> SqliteTaskStore:
    task_store = SqliteTaskStore(database_url)
    task_store.migrate()
    task_store.reset_for_tests()
    return task_store
