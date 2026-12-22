"""The migrations as a whole. Each test starts on a database of its own without tables."""

from collections.abc import Generator

import pytest
from alembic.config import Config
from pytest_alembic import MigrationContext, tests
from sqlalchemy import Connection, Engine, Text, create_engine, event, func, inspect, select, text

from dogear_adapters.postgres.migrate import migration_config, upgrade
from dogear_adapters.postgres.schema import metadata
from dogear_adapters.postgres.temporary import empty_database


@pytest.fixture
def empty_database_url() -> Generator[str]:
    with empty_database() as url:
        yield url


@pytest.fixture
def alembic_config(empty_database_url: str) -> Config:
    return migration_config(empty_database_url)


@pytest.fixture
def alembic_engine(empty_database_url: str) -> Generator[Engine]:
    engine = create_engine(empty_database_url)
    yield engine
    engine.dispose()


@pytest.mark.requirement("MIG-001")
def test_the_migrations_follow_each_other_in_one_line(alembic_runner: MigrationContext) -> None:
    tests.test_single_head_revision(alembic_runner)


@pytest.mark.requirement("MIG-001")
def test_the_migrations_build_a_database_from_nothing(alembic_runner: MigrationContext) -> None:
    tests.test_upgrade(alembic_runner)


@pytest.mark.requirement("MIG-001")
def test_the_migrations_build_the_declared_schema(alembic_runner: MigrationContext) -> None:
    tests.test_model_definitions_match_ddl(alembic_runner)


def check_constraints(database_url: str) -> set[tuple[str, str | None, str]]:
    """Each check constraint as PostgreSQL holds it: its table, its name and its expression."""
    engine = create_engine(database_url)
    inspector = inspect(engine)
    found = {
        (table, constraint["name"], constraint["sqltext"])
        for table in inspector.get_table_names()
        for constraint in inspector.get_check_constraints(table)
    }
    engine.dispose()
    return found


@pytest.mark.requirement("MIG-001")
def test_the_migrations_build_the_declared_check_constraints(
    database_url: str, empty_database_url: str
) -> None:
    """The comparison of Alembic leaves check constraints out."""
    engine = create_engine(empty_database_url)
    metadata.create_all(engine)
    engine.dispose()
    declared = check_constraints(empty_database_url)

    assert declared
    assert check_constraints(database_url) == declared


@pytest.mark.requirement("MIG-002")
def test_a_migration_changes_the_schema_under_the_timeouts(empty_database_url: str) -> None:
    """The migration lint reads the timeouts in the SQL. This reads them on the connection."""
    timeouts: set[tuple[str, str]] = set()

    def shown(connection: Connection, setting: str) -> str:
        return connection.execute(select(func.current_setting(setting, type_=Text))).scalar_one()

    def record(connection: Connection, _cursor: object, statement: str, *_: object) -> None:
        if statement.lstrip().startswith(("CREATE", "ALTER")):
            timeouts.add(
                (shown(connection, "lock_timeout"), shown(connection, "statement_timeout"))
            )

    event.listen(Engine, "before_cursor_execute", record)
    try:
        upgrade(empty_database_url)
    finally:
        event.remove(Engine, "before_cursor_execute", record)

    assert timeouts == {("5s", "1min")}


@pytest.mark.requirement("MIG-002")
def test_books_in_their_languages_survive_the_upgrade_of_the_language_checks(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0004")
    with alembic_engine.begin() as connection:
        for number, language in enumerate(["nl", "en"]):
            _ = connection.execute(
                text(
                    "INSERT INTO books (id, title, language, added_at) "
                    "VALUES (gen_random_uuid(), :title, :language, now())"
                ),
                {"title": f"Book {number}", "language": language},
            )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        rows = connection.execute(text("SELECT language FROM books ORDER BY title")).scalars().all()
    assert list(rows) == ["nl", "en"]
