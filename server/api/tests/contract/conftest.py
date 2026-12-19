"""A PostgreSQL database for the contract test of the core server."""

from collections.abc import Generator

import pytest

from dogear_adapters.postgres.temporary import temporary_database


@pytest.fixture(scope="session")
def database_url() -> Generator[str]:
    with temporary_database() as url:
        yield url
