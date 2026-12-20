# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for requirement MIG-002: a migration keeps what is stored and holds no long lock.

Each test gives the migration lint the SQL or the source of one migration,
with the rule set of the repository, and reads what it reports.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.migration_lint import ADVICE, APPROVED, check_source, check_sql, lint_sql

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TIMEOUTS = "SET lock_timeout = '5s';\nSET statement_timeout = '60s';\n"

# What an oversight looks like in SQL, and the rule of squawk that stops it.
REFUSED = {
    "ALTER TABLE books DROP COLUMN page_count;": "ban-drop-column",
    "DROP TABLE books;": "ban-drop-table",
    "ALTER TABLE books RENAME COLUMN title TO name;": "renaming-column",
    "ALTER TABLE books RENAME TO works;": "renaming-table",
    "ALTER TABLE books ALTER COLUMN title TYPE varchar(200);": "changing-column-type",
    "ALTER TABLE books ADD COLUMN word_count bigint NOT NULL;": "adding-required-field",
    "ALTER TABLE books ALTER COLUMN page_count SET NOT NULL;": "adding-not-nullable-field",
    "ALTER TABLE books ALTER COLUMN title DROP NOT NULL;": "ban-drop-not-null",
    "ALTER TABLE books DROP CONSTRAINT books_pkey;": "ban-drop-constraint",
    "ALTER TABLE books ADD CONSTRAINT books_title_key UNIQUE (title);": (
        "disallowed-unique-constraint"
    ),
    "ALTER TABLE books ADD CONSTRAINT pages CHECK (page_count > 0);": (
        "constraint-missing-not-valid"
    ),
    "ALTER TABLE summaries ADD CONSTRAINT book FOREIGN KEY (id) REFERENCES books (id);": (
        "adding-foreign-key-constraint"
    ),
    "CREATE INDEX books_title ON books (title);": "require-concurrent-index-creation",
    "DROP INDEX books_title;": "require-concurrent-index-deletion",
    "TRUNCATE books CASCADE;": "ban-truncate-cascade",
    "ALTER TABLE books ADD COLUMN subtitle varchar(200);": "prefer-text-field",
}
# What squawk has no rule for, and the lint refuses itself.
ROWS = "changes or removes stored rows"
TIMEOUT = "sets a timeout"
REFUSED_BY_THE_LINT = {
    "DELETE FROM sign_ins;": ROWS,
    "delete from sign_ins where expires_at < now();": ROWS,
    "UPDATE summaries SET text = '';": ROWS,
    "TRUNCATE sign_ins;": ROWS,
    "DO $$ BEGIN EXECUTE 'DROP TABLE books'; END $$;": ROWS,
    "DO $do$ BEGIN DELETE FROM books; END $do$;": ROWS,
    "WITH gone AS (DELETE FROM sign_ins RETURNING account_id) SELECT count(*) FROM gone;": ROWS,
    "INSERT INTO books (id, title) VALUES (gen_random_uuid(), 'The Fox and the Crow')"
    " ON CONFLICT (id) DO UPDATE SET title = 'The Crow';": ROWS,
    "MERGE INTO books USING summaries ON books.id = summaries.id WHEN MATCHED THEN DELETE;": ROWS,
    "/* tidy */ DELETE FROM sign_ins;": ROWS,
    "SET lock_timeout = '1h';": TIMEOUT,
    "SET LOCAL statement_timeout = 0;": TIMEOUT,
    "RESET lock_timeout;": TIMEOUT,
    "RESET ALL;": TIMEOUT,
    "SELECT set_config('lock_timeout', '1h', false);": TIMEOUT,
}
ACCEPTED = (
    "CREATE TABLE quizzes (id uuid PRIMARY KEY, title text NOT NULL, questions integer NOT NULL);",
    "ALTER TABLE books ADD COLUMN word_count bigint;",
)
# What the lint itself leaves alone. Alembic records the revision with the first two.
LEFT_ALONE = (
    "UPDATE alembic_version SET version_num='0002' WHERE alembic_version.version_num = '0001';",
    (
        "INSERT INTO alembic_version (version_num) VALUES ('0001')"
        " RETURNING alembic_version.version_num;"
    ),
    "INSERT INTO quizzes (id, title) VALUES (gen_random_uuid(), 'DELETE; UPDATE it');",
    (
        "ALTER TABLE summaries ADD CONSTRAINT book FOREIGN KEY (book_id) REFERENCES books (id)"
        " ON DELETE CASCADE ON UPDATE CASCADE NOT VALID;"
    ),
    "COMMENT ON TABLE books IS 'Do not truncate; a book is a fact';",
    "-- UPDATE the summaries in a later migration\nALTER TABLE books ADD COLUMN words bigint;",
    'CREATE TABLE "do" ("delete" text);',
)
# A statement that takes a lock, so that squawk asks for the timeouts.
LOCKING = (
    "ALTER TABLE summaries ADD COLUMN book_id uuid;\n"
    "ALTER TABLE summaries ADD CONSTRAINT book FOREIGN KEY (book_id) REFERENCES books (id)"
    " NOT VALID;"
)
# The sources are assembled at run time, so that no check reads them as a migration.
OFFLINE_GUARD = "    if context.is_" + "offline_mode():\n        return\n"
DIFFERENT_OFFLINE = (
    OFFLINE_GUARD,
    "    if op.get_context().as_" + "sql:\n        return\n",
    "    op.get_" + "bind().execute(statement)\n",
    "    op.get_context().bi" + "nd.execute(statement)\n",
    "    op.get_context().conn" + "ection.execute(statement)\n",
)


def in_transaction(statements: str) -> str:
    return f"BEGIN;\n{statements}\nCOMMIT;\n"


def migration(body: str) -> str:
    return f'"""A change."""\n\nfrom alembic import op\n\n\ndef upgrade() -> None:\n{body}'


class MigrationLint(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def report(self, sql: str) -> tuple[bool, str]:
        _ = (self.directory / "0002_change.sql").write_text(sql, encoding="utf-8")
        return lint_sql(self.directory, REPOSITORY_ROOT)

    def own_findings(self, statements: str) -> list[str]:
        sql = in_transaction(TIMEOUTS + statements)
        return [finding.render() for finding in check_sql("0002_change.sql", sql)]

    # --- The rules of squawk -------------------------------------------------

    def test_a_migration_that_loses_data_or_holds_a_long_lock_is_refused(self) -> None:
        for statement, rule in REFUSED.items():
            with self.subTest(statement=statement):
                passed, report = self.report(in_transaction(TIMEOUTS + statement))
                self.assertFalse(passed)
                self.assertIn(rule, report)

    def test_a_migration_that_only_adds_is_accepted(self) -> None:
        for statement in ACCEPTED:
            with self.subTest(statement=statement):
                self.assertEqual(self.report(in_transaction(TIMEOUTS + statement)), (True, ""))

    def test_a_migration_without_timeouts_is_refused(self) -> None:
        passed, report = self.report(in_transaction(LOCKING))
        self.assertFalse(passed)
        self.assertIn("require-lock-timeout", report)
        self.assertIn("require-statement-timeout", report)

    def test_a_finding_names_the_file_of_the_migration_and_how_to_repair_it(self) -> None:
        _, report = self.report(in_transaction(TIMEOUTS + "DROP TABLE books;"))
        self.assertIn("0002_change.sql:4:1", report)
        self.assertNotIn(str(self.directory), report)
        self.assertNotIn("\x1b", report)

    def test_a_directory_without_sql_is_refused(self) -> None:
        passed, report = lint_sql(self.directory, REPOSITORY_ROOT)
        self.assertFalse(passed)
        self.assertIn("no SQL", report)

    # --- What squawk has no rule for -----------------------------------------

    def test_a_migration_that_changes_rows_or_timeouts_is_refused(self) -> None:
        for statement, message in REFUSED_BY_THE_LINT.items():
            with self.subTest(statement=statement):
                passed, report = self.report(in_transaction(TIMEOUTS + statement))
                self.assertFalse(passed)
                self.assertIn(f"0002_change.sql:4: {message}", report)

    def test_statements_that_keep_the_stored_rows_are_left_alone(self) -> None:
        for statement in (*ACCEPTED, *LEFT_ALONE):
            with self.subTest(statement=statement):
                self.assertEqual(self.own_findings(statement), [])

    def test_every_statement_of_a_migration_is_read(self) -> None:
        findings = self.own_findings(
            "ALTER TABLE books ADD COLUMN words bigint;\nDELETE FROM books;"
        )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("0002_change.sql:5: changes or removes stored rows", findings[0])

    def test_sql_that_does_not_start_with_the_timeouts_is_refused(self) -> None:
        for start in (
            "",
            "SET lock_timeout = '1h';\nSET statement_timeout = '60s';\n",
            "SET lock_timeout = '5s';\n",
        ):
            with self.subTest(start=start):
                sql = in_transaction(start + "ALTER TABLE books ADD COLUMN words bigint;")
                findings = [finding.render() for finding in check_sql("0002_change.sql", sql)]
                self.assertEqual(len(findings), 1, findings)
                self.assertIn("0002_change.sql:1: the SQL of a migration starts with", findings[0])

    # --- A step that the maintainer approved ---------------------------------

    def test_an_approved_step_is_accepted(self) -> None:
        approved = f"-- {APPROVED}\nDELETE FROM sign_ins;"
        self.assertEqual(self.report(in_transaction(TIMEOUTS + approved)), (True, ""))

    def test_an_approval_holds_for_one_statement(self) -> None:
        # Alembic ends each statement with a semicolon, also one that is a comment.
        findings = self.own_findings(
            f"-- {APPROVED};\n\nDELETE FROM sign_ins;\n\nDELETE FROM books;"
        )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("0002_change.sql:8: changes or removes stored rows", findings[0])

    def test_the_advice_tells_what_to_do(self) -> None:
        self.assertIn("server/adapters/src/dogear_adapters/postgres/migrations/versions", ADVICE)
        self.assertIn("MIG-002", ADVICE)
        self.assertIn("stop and ask", ADVICE)
        self.assertIn(f"-- {APPROVED}", ADVICE)
        self.assertIn("tools/suppressions.txt", ADVICE)

    # --- The source of a migration -------------------------------------------

    def test_a_migration_that_can_differ_from_its_sql_is_refused(self) -> None:
        for body in DIFFERENT_OFFLINE:
            with self.subTest(body=body):
                findings = check_source("versions/0002_change.py", migration(body))
                self.assertEqual(len(findings), 1, findings)
                rendered = findings[0].render()
                self.assertIn("versions/0002_change.py:7: a migration is written with", rendered)

    def test_a_migration_of_operations_is_accepted(self) -> None:
        for body in (
            "    op.add_column('books', sa.Column('words', sa.BigInteger))\n",
            (
                "    with op.get_context().autocommit_block():\n"
                "        op.create_index('books_title', 'books', ['title'],"
                " postgresql_concurrently=True)\n"
            ),
        ):
            with self.subTest(body=body):
                self.assertEqual(check_source("versions/0002_change.py", migration(body)), [])


if __name__ == "__main__":
    _ = unittest.main()
