import os

import pytest

from muse_loop.postgres import PostgresTaskStore

DEFAULT_DSN = "postgresql://muse:muse@127.0.0.1:5432/muse_loop"


@pytest.fixture(scope="session")
def database_url() -> str:
    return os.environ.get("MUSE_DATABASE_URL", DEFAULT_DSN)


@pytest.fixture
def store(database_url: str) -> PostgresTaskStore:
    task_store = PostgresTaskStore(database_url)
    task_store.migrate()
    task_store.reset_for_tests()
    return task_store
