# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject personal information before it enters the repository.

Goal: no detail about the life of a real person reaches the public
repository, in committed files or in commit messages. A push to a public
repository cannot be recalled, so the git hooks run this check before a
commit exists, and CI repeats it.

The names and email addresses of contributors in commit identities are
public by intent. The check leaves the author, the committer and identity
trailers such as "Co-authored-by" alone.

Two rule sources:

* Generic patterns, defined in this module. Some apply to commit messages
  only.
* Private terms, read from a file outside the repository. That list is
  itself personal information. A match is reported by the line number of
  the term in that file, never by its text.

The module uses the standard library only and runs on Python 3.9, so the
hooks work on a fresh clone.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from re import Match, Pattern
from typing import Callable

PRIVATE_TERMS_ENV = "DOGEAR_PRIVATE_TERMS"
DEFAULT_PRIVATE_TERMS = Path("~/.config/dogear/private-terms.txt")

EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_CONFIGURATION = 2

# Lockfiles hold hashes and version numbers that resemble phone numbers and
# IP addresses. Private terms are still checked in them.
GENERIC_RULE_EXEMPT_FILES = frozenset(
    {"uv.lock", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}
)


class ConfigurationError(Exception):
    """The check cannot run; the message says how to repair the setup."""


@dataclass(frozen=True)
class Finding:
    location: str
    line: int
    column: int
    rule: str
    advice: str

    def render(self) -> str:
        return f"{self.location}:{self.line}:{self.column}: {self.rule}. {self.advice}"


def _never_allowed(_match: Match[str]) -> bool:
    return False


@dataclass(frozen=True)
class Rule:
    name: str
    advice: str
    pattern: Pattern[str]
    is_allowed: Callable[[Match[str]], bool] = _never_allowed

    def findings(self, location: str, line: int, text: str) -> Iterator[Finding]:
        for match in self.pattern.finditer(text):
            if not self.is_allowed(match):
                yield Finding(location, line, match.start() + 1, self.name, self.advice)


# --- Generic patterns -------------------------------------------------------

ALLOWED_EMAIL_ADDRESSES = frozenset(
    {"noreply@anthropic.com", "noreply@github.com", "git@github.com"}
)
ALLOWED_EMAIL_DOMAINS = (
    "users.noreply.github.com",
    "example.com",
    "example.org",
    "example.net",
)
ALLOWED_EMAIL_TOP_LEVEL_DOMAINS = (".example", ".invalid", ".test")


def email_is_allowed(address: str) -> bool:
    address = address.lower()
    if address in ALLOWED_EMAIL_ADDRESSES:
        return True
    domain = address.rpartition("@")[2]
    if any(domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS):
        return True
    return domain.endswith(ALLOWED_EMAIL_TOP_LEVEL_DOMAINS)


# Home directories of service accounts in containers and CI runners.
ALLOWED_HOME_DIRECTORIES = frozenset({"runner", "app", "nonroot", "node"})

LARGEST_OCTET = 255
DOCUMENTATION_IPV4_PREFIXES = ("192.0.2.", "198.51.100.", "203.0.113.")


def _ipv4_is_allowed(match: Match[str]) -> bool:
    octets = [int(group) for group in match.groups()]
    if any(octet > LARGEST_OCTET for octet in octets):
        return True  # Not an address, for example a version number.
    address = match.group(0)
    if octets[0] in (0, 127, 255):
        return True  # Unspecified, loopback and netmask values.
    return address.startswith(DOCUMENTATION_IPV4_PREFIXES)


GENERIC_RULES: tuple[Rule, ...] = (
    Rule(
        name="email address",
        advice="Use a no-reply address or an example.com address",
        pattern=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
        is_allowed=lambda match: email_is_allowed(match.group(0)),
    ),
    Rule(
        name="home directory path",
        advice="Use a path relative to the repository or to the home directory",
        pattern=re.compile(r"(?:/Users|/home)/([A-Za-z0-9._-]+)"),
        is_allowed=lambda match: match.group(1) in ALLOWED_HOME_DIRECTORIES,
    ),
    Rule(
        name="phone number",
        advice="Remove it",
        pattern=re.compile(
            r"(?<![\w+])\+\d{1,3}[ -]?(?:\(0\)[ -]?)?\d(?:[ -]?\d){7,10}(?!\d)"
            r"|(?<![\w.+-])06[ -]?\d{8}(?!\w)"
        ),
    ),
    Rule(
        name="IP address",
        advice="Use a host name, or an address from a documentation range such as 192.0.2.1",
        pattern=re.compile(r"(?<![\w.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\w.])"),
        is_allowed=_ipv4_is_allowed,
    ),
    Rule(
        name="first-person family phrase",
        advice="Describe users in general terms, for example 'a reader' or 'a parent'",
        pattern=re.compile(
            r"\b(?:my|our)\s+(?:son|daughter|kids?|child|children|wife|husband"
            r"|father|mother|dad|mom|mum|family)\b"
            r"|\b(?:mijn|onze?)\s+(?:zoon|dochter|kind|kinderen|vrouw|man"
            r"|vader|moeder|papa|mama|gezin)\b",
            re.IGNORECASE,
        ),
    ),
)


# A commit message states what changed and why, in terms of the product. A
# personal pronoun marks narration: who did what, on which device, with which
# book. The rule is a proxy; it cannot recognise an anecdote written without
# pronouns.
MESSAGE_RULES: tuple[Rule, ...] = (
    Rule(
        name="personal pronoun in a commit message",
        advice="State what changed and why, in terms of the product, without narrating",
        pattern=re.compile(
            r"\b(?:(?i:me|my|mine|we|our|ours|he|him|his|she|her|hers)|I|us|Us)\b(?!/)"
        ),
    ),
)


# --- Private terms ----------------------------------------------------------

REGEX_PREFIX = "re:"


def private_terms_path() -> Path:
    configured = os.environ.get(PRIVATE_TERMS_ENV)
    return Path(configured).expanduser() if configured else DEFAULT_PRIVATE_TERMS.expanduser()


def parse_private_terms(lines: Iterable[str]) -> list[Rule]:
    """Build one rule per term.

    A plain line matches as a whole word, in any letter case. A line that
    starts with ``re:`` is a regular expression. Blank lines and lines that
    start with ``#`` are skipped.
    """
    rules: list[Rule] = []
    for number, raw in enumerate(lines, start=1):
        term = raw.strip()
        if not term or term.startswith("#"):
            continue
        if term.startswith(REGEX_PREFIX):
            source = term[len(REGEX_PREFIX) :].strip()
        else:
            source = rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])"
        try:
            pattern = re.compile(source, re.IGNORECASE)
        except re.error:
            # The reason that `re` gives can quote the term, so it is left out.
            raise ConfigurationError(
                f"Line {number} of the private terms file is not a valid regular expression."
            ) from None
        rules.append(
            Rule(
                name=f"private term (line {number} of the private terms file)",
                advice="Remove it or describe it in general terms",
                pattern=pattern,
            )
        )
    return rules


def load_private_terms(path: Path) -> list[Rule]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ConfigurationError(
            f"The private terms file is missing: {path}\n"
            "Create it with one term per line: names, places and other words that\n"
            "identify the people around this project. An empty file is valid.\n"
            f"Set {PRIVATE_TERMS_ENV} to use another location."
        ) from error
    return parse_private_terms(text.splitlines())


# --- Scanning ---------------------------------------------------------------


def scan_lines(
    location: str, numbered_lines: Iterable[tuple[int, str]], rules: Sequence[Rule]
) -> Iterator[Finding]:
    for number, text in numbered_lines:
        for rule in rules:
            yield from rule.findings(location, number, text)


def rules_for_path(path: str, generic: Sequence[Rule], private: Sequence[Rule]) -> list[Rule]:
    if Path(path).name in GENERIC_RULE_EXEMPT_FILES:
        return list(private)
    return [*private, *generic]


HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
NEW_FILE_PREFIX = "b/"
# A diff that removes a file adds no line. An added line under any other name
# that cannot be read is checked under this name, so that it is never skipped.
UNNAMED_FILE = "(file without a name)"
QUOTE = '"'
ESCAPE = "\\"
# The escapes with which git writes a file name that holds a quote, a
# backslash or a control character. Any other such byte is three octal digits.
ESCAPED_BYTES = {
    "a": 7,
    "b": 8,
    "t": 9,
    "n": 10,
    "v": 11,
    "f": 12,
    "r": 13,
    QUOTE: 34,
    ESCAPE: 92,
}
OCTAL_DIGITS = 3


def unquoted(name: str) -> str:
    """Return the file name that git wrote between double quotes."""
    content = name[1:-1]
    data = bytearray()
    index = 0
    while index < len(content):
        char = content[index]
        following = content[index + 1 : index + 2]
        digits = content[index + 1 : index + 1 + OCTAL_DIGITS]
        if char != ESCAPE:
            data += char.encode()
            index += 1
        elif following in ESCAPED_BYTES:
            data.append(ESCAPED_BYTES[following])
            index += 2
        elif len(digits) == OCTAL_DIGITS and all(digit in "01234567" for digit in digits):
            data.append(int(digits, 8) % 256)
            index += 1 + OCTAL_DIGITS
        else:
            data += char.encode()
            index += 1
    return data.decode(errors="replace")


def new_file_path(target: str) -> str | None:
    """Return the path of a `+++` line of a diff, or None when the diff removes the file."""
    if target.startswith(QUOTE) and target.endswith(QUOTE) and len(target) > 1:
        name = unquoted(target)
    else:
        # git ends a name that holds a space with a tab.
        name = target.removesuffix("\t")
    return name[len(NEW_FILE_PREFIX) :] if name.startswith(NEW_FILE_PREFIX) else None


def added_lines(diff: str) -> Iterator[tuple[str, int, str]]:
    """Yield (path, line number, text) for every line a unified diff adds.

    A line ends where git ends it, at a line feed. Any other character that
    can end a line is part of the text, so no text of a file reads as a line
    of the diff itself.
    """
    path: str | None = None
    line_number = 0
    in_hunk = False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            path, in_hunk = None, False
        elif not in_hunk and line.startswith("+++ "):
            path = new_file_path(line[4:])
        elif (header := HUNK_HEADER.match(line)) is not None:
            line_number, in_hunk = int(header.group(1)), True
        elif in_hunk:
            if line.startswith("+"):
                yield path or UNNAMED_FILE, line_number, line[1:]
                line_number += 1
            elif line.startswith(" "):
                line_number += 1


WITHHELD_NAME = "(file name withheld)"


def scan_diff(
    diff: str,
    prefix: str,
    generic: Sequence[Rule],
    private: Sequence[Rule],
    *,
    withhold_private_names: bool = False,
) -> Iterator[Finding]:
    """Check the lines that a diff adds.

    A finding names its file. Where the output is kept, as in CI, a file name
    that holds a private term is withheld.
    """
    for path, number, text in added_lines(diff):
        named = any(rule.pattern.search(path) for rule in private)
        shown = WITHHELD_NAME if withhold_private_names and named else path
        yield from scan_lines(
            prefix + shown, [(number, text)], rules_for_path(path, generic, private)
        )


COMMENT_PREFIX = "#"
SCISSORS = "# ------------------------ >8 ------------------------"


IDENTITY_TRAILER = re.compile(r"^[A-Za-z]+(?:-[A-Za-z]+)*-by: .+ <[^<>\s]+>$", re.IGNORECASE)


def message_lines(message: str) -> Iterator[tuple[int, str]]:
    """Yield the lines to check.

    Skipped: comments and everything below the scissors line, which git
    removes, and identity trailers, which name contributors by intent.
    """
    for number, line in enumerate(message.splitlines(), start=1):
        if line.rstrip() == SCISSORS:
            return
        if not line.startswith(COMMENT_PREFIX) and IDENTITY_TRAILER.match(line.strip()) is None:
            yield number, line


def scan_message(
    location: str, message: str, generic: Sequence[Rule], private: Sequence[Rule]
) -> Iterator[Finding]:
    yield from scan_lines(location, message_lines(message), [*private, *generic, *MESSAGE_RULES])


# --- Git --------------------------------------------------------------------


def git(*arguments: str) -> str:
    """Return what a git command prints, with each character as git wrote it.

    The output is read as bytes: read as text, a carriage return in a file
    would arrive as the end of a line.
    """
    try:
        completed = subprocess.run(
            ["git", "-c", "core.quotePath=false", *arguments],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError as error:
        raise ConfigurationError("git is not installed") from error
    if completed.returncode != 0:
        reason = completed.stderr.decode(errors="replace").strip()
        raise ConfigurationError(f"git {' '.join(arguments)} failed:\n{reason}")
    return completed.stdout.decode(errors="replace")


# The diff that the check reads has one form, whatever the attributes of a
# file and the git configuration of a contributor say: every file is text,
# no program of a contributor writes or converts it, a renamed file is a new
# file, and the prefixes of the paths are fixed.
DIFF_OPTIONS = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--text",
    "--no-renames",
    "--no-relative",
    "--src-prefix=a/",
    f"--dst-prefix={NEW_FILE_PREFIX}",
    "-U0",
)
# A merge is read as the change it makes to its first parent.
MERGE_DIFF = "--diff-merges=first-parent"


def check_staged(generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    findings = list(scan_diff(git("diff", "--cached", *DIFF_OPTIONS), "", generic, private))
    paths = git("diff", "--cached", "--name-only", "-z").split("\0")
    for path in filter(None, paths):
        findings.extend(scan_lines(f"{path} (file name)", [(1, path)], private))
    return findings


def check_message(path: Path, generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    message = path.read_text(encoding="utf-8", errors="replace")
    return list(scan_message("commit message", message, generic, private))


def check_range(revisions: str, generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    """Check every commit in a revision range: content, file names and message.

    CI keeps what this prints, so no finding shows a file name that holds a private term.
    """
    findings: list[Finding] = []
    for commit in git("rev-list", "--reverse", revisions).split():
        short = commit[:10]
        message = git("show", "-s", "--format=%B", commit)
        findings.extend(scan_message(f"message of {short}", message, generic, private))
        diff = git("show", "--format=", MERGE_DIFF, *DIFF_OPTIONS, commit)
        findings.extend(scan_diff(diff, f"{short}:", generic, private, withhold_private_names=True))
        # The files that the commit adds or changes. A removed file has no name to check.
        names = git("show", "--format=", MERGE_DIFF, "--name-only", "--diff-filter=d", "-z", commit)
        for path in filter(None, names.split("\0")):
            findings.extend(scan_lines(f"{short} (file name)", [(1, path)], private))
    return findings


NO_TERMS_NOTICE = """\
## Privacy check

This run had no private terms, so only the committed patterns ran. The
maintainer runs `make privacy-check` with the private terms before the
change is merged.
"""


def check_terms(private: Sequence[Rule], secret: str) -> str:
    """Return what a run says about its private terms. A run that needs them fails without."""
    if private:
        return ""
    if secret:
        raise ConfigurationError(
            f"The private terms are empty. This run reads them from the secret {secret} of"
            " the repository: add that secret, with one term per line."
        )
    return NO_TERMS_NOTICE


def check_text(
    label: str, text: str, generic: Sequence[Rule], private: Sequence[Rule]
) -> list[Finding]:
    numbered = enumerate(text.splitlines(), start=1)
    return list(scan_lines(label, numbered, [*private, *generic]))


# --- Command line -----------------------------------------------------------


class Arguments(argparse.Namespace):
    """The parsed command line, typed so that no value is of an unknown type."""

    command: str = ""
    file: Path = Path()
    revisions: str = ""
    label: str = "text"
    secret: str = ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="privacy_check", description="Reject personal information before it is committed."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _ = commands.add_parser("staged", help="check the staged changes")
    message = commands.add_parser("message", help="check a commit message file")
    _ = message.add_argument("file", type=Path)
    revisions = commands.add_parser("range", help="check every commit in a revision range")
    _ = revisions.add_argument("revisions", help="for example origin/main..HEAD")
    text = commands.add_parser("text", help="check text read from standard input")
    _ = text.add_argument("--label", default="text", help="name shown in findings")
    terms = commands.add_parser("terms", help="say whether the run has private terms")
    _ = terms.add_argument("--secret", default="", help="the secret that must hold the terms")
    return parser


def run(arguments: Arguments) -> list[Finding]:
    private = load_private_terms(private_terms_path())
    if arguments.command == "staged":
        return check_staged(GENERIC_RULES, private)
    if arguments.command == "message":
        return check_message(arguments.file, GENERIC_RULES, private)
    if arguments.command == "range":
        return check_range(arguments.revisions, GENERIC_RULES, private)
    if arguments.command == "terms":
        print(check_terms(private, arguments.secret), end="")
        return []
    return check_text(arguments.label, sys.stdin.read(), GENERIC_RULES, private)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv, namespace=Arguments())
    try:
        findings = run(arguments)
    except ConfigurationError as error:
        print(f"privacy check cannot run: {error}", file=sys.stderr)
        return EXIT_CONFIGURATION
    if not findings:
        return EXIT_CLEAN
    print("privacy check: personal information found.", file=sys.stderr)
    for finding in findings:
        print(f"  {finding.render()}", file=sys.stderr)
    print(
        "The repository describes its users in general terms and holds no details"
        " about real people.",
        file=sys.stderr,
    )
    return EXIT_FINDINGS


if __name__ == "__main__":
    sys.exit(main())
