# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the first line of a commit message, and refuse a link to an agent session.

Goal: the history reads as a list of changes of the product, each with its
kind, and holds no link to a session of a coding agent, which is private to the
person who ran it. The first line of a message is ``<type>: <what changed>``. A scope in
parentheses and ``!`` for a breaking change may follow the type.

A message that git writes itself is exempt: a merge, a revert, a revert of a
revert, and a commit that a rebase squashes into another one.

The ``commit-msg`` git hook runs this check on the message file before git
stores the message, and ``make privacy-check`` repeats it on the commits of
a revision range. A finding names the commit and never repeats the text of
its message, which the privacy check reads.

The module uses the standard library only and runs on Python 3.9.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from tools import privacy_check
from tools.privacy_check import ConfigurationError

TYPES = (
    "feat",
    "fix",
    "docs",
    "test",
    "ci",
    "build",
    "chore",
    "refactor",
    "perf",
    "style",
    "revert",
)
FORM = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([^()\s]+\))?!?: \S")
WRITTEN_BY_GIT = re.compile(r'^(?:Merge |(?:Revert|Reapply) "|(?:fixup|squash|amend)! )')
# A session is private to the person who ran it; the repository is public.
SESSION_LINK = re.compile(r"claude\.ai/code/session|^Claude-Session:", re.IGNORECASE)
ADVICE = (
    "Write the first line as `<type>: <what changed>`, such as"
    " `feat: show the reading time of a book`.\n"
    f"The types are: {', '.join(TYPES)}.\n"
    "A scope and `!` for a breaking change may follow the type, as in `fix(books)!: ...`."
)

EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_CONFIGURATION = 2


STARTS_AS_COMMENT = (
    "The first line starts with `#`. Git removes such a line only from a message that was"
    " written in its editor; with `-m` or `-F` git stores it as the first line."
)


def kept_lines(message: str, *, edited: bool) -> list[str]:
    """Return the lines that git keeps of a message.

    Git removes the comments of a message that was edited. It stores any
    other message as written.
    """
    if edited:
        return [
            line for _, line, is_comment in privacy_check.edited_lines(message) if not is_comment
        ]
    return message.splitlines()


def first_line(message: str, *, edited: bool) -> str | None:
    """Return the first line that git keeps of a message, or None when it keeps none."""
    return next((line for line in kept_lines(message, edited=edited) if line.strip()), None)


def follows_the_form(line: str) -> bool:
    return FORM.match(line) is not None or WRITTEN_BY_GIT.match(line) is not None


def findings(name: str, message: str, *, edited: bool = False) -> list[str]:
    """Return what is wrong with a message.

    A message without a line passes: git itself refuses it.
    """
    found: list[str] = []
    if any(SESSION_LINK.search(line) for line in kept_lines(message, edited=edited)):
        found.append(f"{name}: a link to an agent session. Remove the line that holds it.")
    line = first_line(message, edited=edited)
    if line is None or follows_the_form(line):
        return found
    found.append(f"{name}: the first line does not follow Conventional Commits.")
    if line.startswith(privacy_check.COMMENT_PREFIX):
        found.append(STARTS_AS_COMMENT)
    return found


def check_file(path: Path) -> list[str]:
    try:
        message = path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise ConfigurationError(f"the message file cannot be read: {error.strerror}") from error
    edited = os.environ.get(privacy_check.EDITOR_VARIABLE) != privacy_check.NO_EDITOR
    return findings("commit message", message, edited=edited)


def check_range(revisions: str) -> list[str]:
    """Check the stored message of each commit of a revision range."""
    commits = privacy_check.git("rev-list", "--reverse", revisions).split()
    return [
        finding
        for commit in commits
        for finding in findings(
            f"message of {commit[:10]}", privacy_check.git("show", "-s", "--format=%B", commit)
        )
    ]


class Arguments(argparse.Namespace):
    """The parsed command line, typed so that no value is of an unknown type."""

    command: str = ""
    file: Path = Path()
    revisions: str = ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="commit_message", description="Check the form of the first line of a commit message."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    file = commands.add_parser("file", help="check a commit message file")
    _ = file.add_argument("file", type=Path)
    revisions = commands.add_parser("range", help="check every commit in a revision range")
    _ = revisions.add_argument("revisions", help="for example origin/main..HEAD")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv, namespace=Arguments())
    try:
        if arguments.command == "file":
            found = check_file(arguments.file)
        else:
            found = check_range(arguments.revisions)
    except ConfigurationError as error:
        print(f"commit message check cannot run: {error}", file=sys.stderr)
        return EXIT_CONFIGURATION
    if not found:
        return EXIT_CLEAN
    for finding in found:
        print(finding, file=sys.stderr)
    print(ADVICE, file=sys.stderr)
    return EXIT_FINDINGS


if __name__ == "__main__":
    sys.exit(main())
