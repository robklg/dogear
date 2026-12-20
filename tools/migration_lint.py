# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject a migration that loses stored data or holds a long lock.

Goal: an instance is upgraded while its household uses it, and keeps every
fact. The SQL of each migration is written without a database. squawk reads
it with the rule set of ``.squawk.toml``, which covers changes of the schema.
The lint itself refuses what squawk has no rule for: a statement that changes
or removes stored rows, a statement that sets a timeout, and a migration
whose SQL can differ from what an instance runs.

The exit status is non-zero when a migration has a finding. The module uses
the standard library only; it runs on the Python of the project, which
writes the SQL.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from tools import install_tools, privacy_check
from tools.privacy_check import ConfigurationError

SQUAWK = install_tools.DIRECTORY / "squawk"
RULE_SET = ".squawk.toml"
MIGRATIONS = "server/adapters/src/dogear_adapters/postgres/migrations/versions"
SQL_WRITER = "dogear_adapters.postgres.migration_sql"
# squawk colours its report and links each rule, also when no terminal reads it.
TERMINAL_CODES = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;;[^\x1b]*\x1b\\")

# The comment before a statement that the maintainer approved. The lint itself
# skips that statement. `tools/suppression_ratchet.py` counts the comment in a
# migration, and the one with which squawk skips a statement.
APPROVED = "migration-lint-ignore"
# How `migrations/env.py` starts the SQL of every migration.
START = ("BEGIN", "SET lock_timeout = '5s'", "SET statement_timeout = '60s'")
# The parts of SQL in which a semicolon or a keyword is not code: a comment, a
# text, a quoted name. A semicolon ends a statement.
PART = re.compile(
    r"""--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'|"(?:[^"]|"")*"|\$(\w*)\$.*?\$\1\$|;""", re.DOTALL
)
COMMENT_STARTS = ("--", "/*")
TIMEOUT = re.compile(r"\b(?:lock_timeout|statement_timeout)\b", re.IGNORECASE)
RESET_OF_ALL = (["RESET", "ALL"], ["DISCARD", "ALL"])
# A statement of these kinds changes or removes rows. One of the kinds below
# them does so when it holds an UPDATE or a DELETE.
ROW_CHANGES = ("DELETE", "TRUNCATE", "DO", "MERGE")
MAY_CHANGE_ROWS = ("UPDATE", "WITH", "INSERT")
ROW_CHANGE = re.compile(r"\b(?:UPDATE|DELETE)\b")
# The statement with which Alembic records the revision of a database.
REVISION_RECORD = re.compile(
    r"UPDATE alembic_version SET version_num='' WHERE alembic_version\.version_num = ''"
)
# What tells a migration whether a database is there. A migration that asks
# can do online what its SQL does not show.
ONLINE_ONLY = re.compile(r"\b(?:is_offline_mode|as_sql|get_bind)\b|\.(?:bind|connection)\b")

START_MESSAGE = (
    "the SQL of a migration starts with BEGIN and the two timeouts of migrations/env.py: "
    + "; ".join(START[1:])
)
TIMEOUT_MESSAGE = "sets a timeout; a migration runs with the timeouts of migrations/env.py"
ROWS_MESSAGE = (
    "changes or removes stored rows; such a step is the maintainer's decision: stop and ask"
)
SOURCE_MESSAGE = (
    "a migration is written with op.* only; `{name}` lets it do on a database what its SQL"
    " does not show"
)
UNWRITTEN = (
    "migration lint: the SQL of the migrations cannot be written; the error is above. A"
    " migration is written with op.* only, so that it runs without a database"
)
ADVICE = f"""\
migration lint: each .sql file above holds the SQL of the migration with the same name under
{MIGRATIONS}.
A migration keeps what is stored and holds no long lock (MIG-002). Make the change in steps
that each leave the running app working, as the help of the finding says: add the new shape,
move the data in a later migration, and remove nothing.
A step that changes or removes stored rows, or that removes or rewrites a part of the schema,
is the maintainer's decision: stop and ask.
The maintainer records an approved step in two places: a comment line before the statement in
the migration, `-- {APPROVED}` or for a finding of squawk `-- squawk-ignore <rule>`, and the
file of the migration with its count and the reason in tools/suppressions.txt."""


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


@dataclass(frozen=True)
class Statement:
    line: int
    # The statement without its comments.
    text: str
    # The text with every piece of text emptied, so that a word in it is a keyword or a name.
    code: str
    approved: bool


def statements(sql: str) -> Iterator[Statement]:
    """Split SQL into its statements. A semicolon in a comment or a text ends none."""
    start = position = 0
    # Each piece as code and as text. A comment is neither and is kept apart.
    pieces: list[tuple[str, str]] = []
    comments: list[str] = []
    for part in PART.finditer(sql):
        between = sql[position : part.start()]
        pieces.append((between, between))
        position = part.end()
        piece = part.group(0)
        if piece == ";":
            statement = build(sql, start, pieces, comments)
            if statement is not None:
                yield statement
            start, pieces, comments = position, [], []
        elif piece.startswith(COMMENT_STARTS):
            comments.append(piece)
            pieces.append((" ", " "))
        elif piece.startswith('"'):
            pieces.append((piece, piece))
        else:
            pieces.append(("''", piece))
    pieces.append((sql[position:], sql[position:]))
    statement = build(sql, start, pieces, comments)
    if statement is not None:
        yield statement


def build(
    sql: str, start: int, pieces: list[tuple[str, str]], comments: list[str]
) -> Statement | None:
    text = " ".join("".join(piece for _, piece in pieces).split())
    if not text:
        return None
    blank = len(sql[start:]) - len(sql[start:].lstrip())
    return Statement(
        line=sql.count("\n", 0, start + blank) + 1,
        text=text,
        code=" ".join("".join(code for code, _ in pieces).split()),
        approved=any(APPROVED in comment for comment in comments),
    )


def problem_of(statement: Statement) -> str | None:
    """Return what the lint itself refuses in a statement, or None."""
    words = statement.code.upper().split()
    if TIMEOUT.search(statement.text) or words[:2] in RESET_OF_ALL:
        return TIMEOUT_MESSAGE
    if words[0] in ROW_CHANGES:
        return ROWS_MESSAGE
    if (
        words[0] in MAY_CHANGE_ROWS
        and ROW_CHANGE.search(statement.code.upper())
        and not REVISION_RECORD.fullmatch(statement.code)
    ):
        return ROWS_MESSAGE
    return None


def check_sql(path: str, sql: str) -> list[Finding]:
    """What squawk has no rule for: changed rows, changed timeouts."""
    found = list(statements(sql))
    if tuple(statement.text for statement in found[: len(START)]) != START:
        return [Finding(path, 1, START_MESSAGE)]
    findings: list[Finding] = []
    for statement in found[len(START) :]:
        problem = None if statement.approved else problem_of(statement)
        if problem is not None:
            findings.append(Finding(path, statement.line, problem))
    return findings


def check_source(path: str, source: str) -> list[Finding]:
    """A migration whose SQL shows everything that it does on a database."""
    findings: list[Finding] = []
    for number, line in enumerate(source.splitlines(), start=1):
        asked = ONLINE_ONLY.search(line)
        if asked is not None:
            name = asked.group(0).lstrip(".")
            findings.append(Finding(path, number, SOURCE_MESSAGE.format(name=name)))
    return findings


def lint_sql(directory: Path, root: Path) -> tuple[bool, str]:
    """Lint the SQL files of a directory. Return whether all pass, and the report."""
    files = sorted(path.name for path in directory.glob("*.sql"))
    if not files:
        return False, "migration lint: there is no SQL to read; every instance has migrations"
    completed = subprocess.run(
        [str(root / SQUAWK), "--config", str(root / RULE_SET), *files],
        check=False,
        cwd=directory,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    report = [] if completed.returncode == 0 else [TERMINAL_CODES.sub("", completed.stdout).strip()]
    for name in files:
        sql = (directory / name).read_text(encoding="utf-8")
        report.extend(finding.render() for finding in check_sql(name, sql))
    return not report, "\n".join(report)


def main() -> int:
    try:
        root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    except ConfigurationError as error:
        print(f"migration lint cannot run: {error}", file=sys.stderr)
        return 2
    if not (root / SQUAWK).is_file():
        print("migration lint cannot run: squawk is missing; run: make setup", file=sys.stderr)
        return 2
    report: list[str] = []
    for source in sorted((root / MIGRATIONS).glob("*.py")):
        path = source.relative_to(root).as_posix()
        findings = check_source(path, source.read_text(encoding="utf-8"))
        report.extend(finding.render() for finding in findings)
    with tempfile.TemporaryDirectory() as directory:
        written = subprocess.run([sys.executable, "-m", SQL_WRITER, directory], check=False)
        if written.returncode == 0:
            passed, sql_report = lint_sql(Path(directory), root)
        else:
            passed, sql_report = False, UNWRITTEN
    if passed and not report:
        return 0
    print("\n".join([*report, sql_report]).strip(), file=sys.stderr)
    print(ADVICE, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
