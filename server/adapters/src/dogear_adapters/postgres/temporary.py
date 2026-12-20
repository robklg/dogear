"""A database that exists for the duration of a test run.

The contract tests use a PostgreSQL server that is already running:
``make db-up`` locally, a service container in CI. Each run gets a database
of its own on that server, with the migrations applied. A test of the
migrations themselves gets a database without tables.
"""

import os
from collections.abc import Generator
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import create_engine, make_url, text

from dogear_adapters.postgres.migrate import DATABASE_URL_VARIABLE, upgrade
from dogear_adapters.postgres.schema import metadata


@contextmanager
def empty_database() -> Generator[str]:
    """Create a database without tables next to the configured one. Yield its URL."""
    server_url = make_url(os.environ[DATABASE_URL_VARIABLE])
    name = f"dogear_test_{uuid4().hex}"
    server = create_engine(server_url, isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as connection:
            _ = connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield server_url.set(database=name).render_as_string(hide_password=False)
    finally:
        with server.connect() as connection:
            _ = connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        server.dispose()


@contextmanager
def temporary_database() -> Generator[str]:
    """Create a migrated database next to the configured one. Yield its URL."""
    with empty_database() as url:
        upgrade(url)
        yield url


def empty_tables(database_url: str) -> None:
    """Remove every row, so that a test starts from nothing."""
    engine = create_engine(database_url)
    tables = ", ".join(f'"{table.name}"' for table in metadata.sorted_tables)
    with engine.begin() as connection:
        _ = connection.execute(text(f"TRUNCATE {tables}"))
    engine.dispose()
