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


@pytest.mark.requirement("ACC-009")
@pytest.mark.requirement("SES-014")
@pytest.mark.requirement("MIG-002")
def test_an_account_and_a_reading_session_of_before_goals_have_none(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0021")
    with alembic_engine.begin() as connection:
        _ = connection.execute(
            text(
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        account = connection.execute(text("SELECT goals, theme FROM accounts")).one()
        session = connection.execute(text("SELECT goals FROM reading_sessions")).one()
    assert (tuple(account), tuple(session)) == (([], None), ([],))


@pytest.mark.requirement("SES-005")
@pytest.mark.requirement("MIG-002")
def test_a_reading_session_of_before_pauses_has_one_reading_interval(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0027")
    with alembic_engine.begin() as connection:
        _ = connection.execute(
            text(
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at, stopped_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now(), now() "
                "FROM accounts, books"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        session = connection.execute(text("SELECT stopped_at IS NULL FROM reading_sessions")).one()
        pauses = connection.execute(text("SELECT place FROM reading_pauses")).all()
    assert (tuple(session), len(pauses)) == ((False,), 0)


@pytest.mark.requirement("THEME-001")
@pytest.mark.requirement("MIG-002")
def test_an_account_of_before_purchases_keeps_its_theme_and_has_none(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0026")
    with alembic_engine.begin() as connection:
        _ = connection.execute(
            text(
                "INSERT INTO accounts (id, name, name_key, role, password_hash, theme) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash', 'dark')"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        account = connection.execute(text("SELECT name, theme FROM accounts")).one()
        purchases = connection.execute(text("SELECT theme FROM theme_purchases")).all()
    assert (tuple(account), len(purchases)) == (("Bookworm", "dark"), 0)


@pytest.mark.requirement("SES-015")
@pytest.mark.requirement("SCORE-006")
@pytest.mark.requirement("MIG-002")
def test_a_reading_session_of_before_days_has_none(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0023")
    with alembic_engine.begin() as connection:
        _ = connection.execute(
            text(
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        session = connection.execute(text("SELECT day FROM reading_sessions")).one()
    assert tuple(session) == (None,)


@pytest.mark.requirement("QUIZ-007")
@pytest.mark.requirement("QUIZ-006")
@pytest.mark.requirement("MIG-002")
def test_an_assessment_of_before_kinds_asks_basic_questions_and_quotes_nothing(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0022")
    with alembic_engine.begin() as connection:
        _ = connection.execute(
            text(
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO reading_session_assessments "
                "(id, reading_session_id, model_id, rubric_version, assessed_at) "
                "SELECT gen_random_uuid(), id, 'model-a', 'assessment-1', now() "
                "FROM reading_sessions"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO assessment_findings "
                "(assessment_id, position, kind, text, summary_quote, passage_quote) "
                "SELECT id, 0, 'missing', 'The wait.', '', 'waited' "
                "FROM reading_session_assessments"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO questions (id, assessment_id, position, text, first_option, "
                "second_option, third_option, right_option, quote) "
                "SELECT gen_random_uuid(), id, 0, 'Who?', 'a', 'b', 'c', 0, 'waited' "
                "FROM reading_session_assessments"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        question = connection.execute(text("SELECT kind FROM questions")).one()
        finding = connection.execute(text("SELECT quoted, page FROM assessment_findings")).one()
    assert (tuple(question), tuple(finding)) == (("basic",), (False, None))


@pytest.mark.requirement("MIG-002")
def test_a_stored_question_asks_about_no_word_and_a_stored_scan_has_no_underline(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0024")
    with alembic_engine.begin() as connection:
        for statement in (
            (
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            ),
            (
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            ),
            (
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books"
            ),
            (
                "INSERT INTO reading_session_assessments "
                "(id, reading_session_id, model_id, rubric_version, assessed_at) "
                "SELECT gen_random_uuid(), id, 'model-a', 'assessment-2', now() "
                "FROM reading_sessions"
            ),
            (
                "INSERT INTO questions (id, assessment_id, position, text, first_option, "
                "second_option, third_option, right_option, quote) "
                "SELECT gen_random_uuid(), id, 0, 'Who?', 'a', 'b', 'c', 0, 'waited' "
                "FROM reading_session_assessments"
            ),
            (
                "INSERT INTO scans (id, reading_session_id, taken_at, model_id) "
                "SELECT gen_random_uuid(), id, now(), 'model-p' FROM reading_sessions"
            ),
        ):
            _ = connection.execute(text(statement))

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        question = connection.execute(text("SELECT unknown_word_id FROM questions")).one()
        scan = connection.execute(text("SELECT underlined FROM scans")).one()
    assert (tuple(question), tuple(scan)) == ((None,), ([],))


@pytest.mark.requirement("MIG-002")
def test_a_database_from_before_challenges_keeps_its_facts_and_has_none(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0025")
    with alembic_engine.begin() as connection:
        for statement in (
            (
                "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                "VALUES (gen_random_uuid(), 'Bookworm', 'bookworm', 'reader', 'a hash')"
            ),
            (
                "INSERT INTO books (id, title, language, added_at) "
                "VALUES (gen_random_uuid(), 'Read', 'en', now())"
            ),
            (
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books"
            ),
        ):
            _ = connection.execute(text(statement))

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        counts = connection.execute(
            text(
                "SELECT (SELECT count(*) FROM reading_sessions), (SELECT count(*) FROM challenges)"
            )
        ).one()
    assert tuple(counts) == (1, 0)


@pytest.mark.requirement("BOOK-016")
def test_a_stored_book_goes_to_who_read_it_and_an_unread_one_to_everyone(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0020")
    with alembic_engine.begin() as connection:
        for name, role in (("Bookworm", "reader"), ("Owl", "reader"), ("Parent", "parent")):
            _ = connection.execute(
                text(
                    "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                    "VALUES (gen_random_uuid(), :name, :key, :role, 'a hash')"
                ),
                {"name": name, "key": name.lower(), "role": role},
            )
        for title in ("Read", "Finished", "Unread"):
            _ = connection.execute(
                text(
                    "INSERT INTO books (id, title, language, added_at) "
                    "VALUES (gen_random_uuid(), :title, 'en', now())"
                ),
                {"title": title},
            )
        _ = connection.execute(
            text(
                "INSERT INTO reading_sessions (id, reader_id, book_id, started_at) "
                "SELECT gen_random_uuid(), accounts.id, books.id, now() FROM accounts, books "
                "WHERE accounts.name = 'Bookworm' AND books.title = 'Read'"
            )
        )
        _ = connection.execute(
            text(
                "INSERT INTO finished_books (reader_id, book_id, finished_at) "
                "SELECT accounts.id, books.id, now() FROM accounts, books "
                "WHERE accounts.name = 'Owl' AND books.title = 'Finished'"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT books.title, accounts.name FROM account_books "
                "JOIN books ON books.id = book_id JOIN accounts ON accounts.id = account_id "
                "ORDER BY books.title, accounts.name"
            )
        ).all()
    assert [tuple(row) for row in rows] == [
        ("Finished", "Owl"),
        ("Read", "Bookworm"),
        ("Unread", "Bookworm"),
        ("Unread", "Owl"),
        ("Unread", "Parent"),
    ]


@pytest.mark.requirement("BOOK-019")
@pytest.mark.requirement("MIG-002")
def test_a_book_belongs_to_every_account_with_a_reading_session_in_it(
    alembic_runner: MigrationContext, alembic_engine: Engine
) -> None:
    _ = alembic_runner.migrate_up_before("0032")
    with alembic_engine.begin() as connection:
        for name, role in (("Bookworm", "reader"), ("Owl", "reader"), ("Parent", "parent")):
            _ = connection.execute(
                text(
                    "INSERT INTO accounts (id, name, name_key, role, password_hash) "
                    "VALUES (gen_random_uuid(), :name, :key, :role, 'a hash')"
                ),
                {"name": name, "key": name.lower(), "role": role},
            )
        for title in ("Handed in", "Unfinished", "Finished", "Nobody"):
            _ = connection.execute(
                text(
                    "INSERT INTO books (id, title, language, added_at) "
                    "VALUES (gen_random_uuid(), :title, 'en', now())"
                ),
                {"title": title},
            )
        for name, title in (("Bookworm", "Handed in"), ("Bookworm", "Unfinished")):
            _ = connection.execute(
                text(
                    "INSERT INTO account_books (account_id, book_id) "
                    "SELECT accounts.id, books.id FROM accounts, books "
                    "WHERE accounts.name = :name AND books.title = :title"
                ),
                {"name": name, "title": title},
            )
        # The reader read twice in one book, the parent once in it and once in another.
        for name, title, ended in (
            ("Bookworm", "Handed in", True),
            ("Bookworm", "Handed in", True),
            ("Parent", "Handed in", True),
            ("Parent", "Unfinished", False),
            ("Owl", "Nobody", True),
        ):
            _ = connection.execute(
                text(
                    "INSERT INTO reading_sessions "
                    "(id, reader_id, book_id, started_at, completed_without_summary_at) "
                    "SELECT gen_random_uuid(), accounts.id, books.id, now(), "
                    "CASE WHEN :ended THEN now() END FROM accounts, books "
                    "WHERE accounts.name = :name AND books.title = :title"
                ),
                {"name": name, "title": title, "ended": ended},
            )
        _ = connection.execute(
            text(
                "INSERT INTO finished_books (reader_id, book_id, finished_at) "
                "SELECT accounts.id, books.id, now() FROM accounts, books "
                "WHERE accounts.name = 'Owl' AND books.title = 'Finished'"
            )
        )

    _ = alembic_runner.migrate_up_to("heads")

    with alembic_engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT books.title, accounts.name FROM account_books "
                "JOIN books ON books.id = book_id JOIN accounts ON accounts.id = account_id "
                "ORDER BY books.title, accounts.name"
            )
        ).all()
    assert [tuple(row) for row in rows] == [
        ("Handed in", "Bookworm"),
        ("Handed in", "Parent"),
        ("Nobody", "Owl"),
        ("Unfinished", "Bookworm"),
        ("Unfinished", "Parent"),
    ]
