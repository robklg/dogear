"""The SQL of the migrations, as the migration lint reads it: written without a database."""

from pathlib import Path

from dogear_adapters.postgres.migration_sql import migration_sql, write_migration_sql

VERSIONS = Path(__file__).parents[1] / "src/dogear_adapters/postgres/migrations/versions"
MIGRATIONS = sorted(path.stem for path in VERSIONS.glob("[0-9]*.py"))


def test_every_migration_has_its_sql_under_the_name_of_its_file() -> None:
    assert MIGRATIONS
    assert list(migration_sql()) == MIGRATIONS


def test_the_sql_of_a_migration_holds_its_statements_in_one_transaction() -> None:
    sql = migration_sql()["0001_walking_skeleton"]

    assert "CREATE TABLE reading_sessions" in sql
    assert sql.count("BEGIN;") == 1
    assert sql.count("COMMIT;") == 1


def test_the_sql_sets_the_timeouts_before_the_first_statement_of_the_migration() -> None:
    sql = migration_sql()["0001_walking_skeleton"]

    assert 0 < sql.index("SET lock_timeout") < sql.index("CREATE TABLE")
    assert 0 < sql.index("SET statement_timeout") < sql.index("CREATE TABLE")


def test_the_sql_leaves_out_the_table_in_which_alembic_keeps_the_revision() -> None:
    sql = migration_sql()["0001_walking_skeleton"]

    assert "CREATE TABLE alembic_version" not in sql
    assert "INSERT INTO alembic_version" in sql


def test_the_sql_is_written_as_one_file_for_each_migration(tmp_path: Path) -> None:
    write_migration_sql(tmp_path)

    assert sorted(path.name for path in tmp_path.iterdir()) == [
        f"{name}.sql" for name in MIGRATIONS
    ]
    assert "CREATE TABLE books" in (tmp_path / "0001_walking_skeleton.sql").read_text("utf-8")
