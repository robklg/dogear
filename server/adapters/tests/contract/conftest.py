"""A PostgreSQL database for the contract tests, empty at the start of each test."""

from collections.abc import AsyncGenerator, Generator

import pytest

from dogear_adapters.postgres.storage import PostgresDatabase, create_engine
from dogear_adapters.postgres.temporary import empty_tables, temporary_database


@pytest.fixture(scope="session")
def database_url() -> Generator[str]:
    with temporary_database() as url:
        yield url


@pytest.fixture
async def postgres(database_url: str) -> AsyncGenerator[PostgresDatabase]:
    empty_tables(database_url)
    engine = create_engine(database_url, pooled=False)
    yield PostgresDatabase(engine)
    await engine.dispose()
