# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject personal information before it enters the repository.

Goal: no detail about the life of a real person reaches the public
repository, in committed files or in commit messages. A push to a public
repository cannot be recalled, so the git hooks run this check before a
commit exists and before a push. A check on a host runs too late.

The names and email addresses of contributors in commit identities are
public by intent. The check leaves the author, the committer and identity
trailers such as "Co-authored-by" alone.

Two rule sources:

* Generic patterns, defined in this module. Some apply to commit messages
  only, and one to the name of a file that a change adds.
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


EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

GENERIC_RULES: tuple[Rule, ...] = (
    Rule(
        name="email address",
        advice="Use a no-reply address or an example.com address",
        pattern=EMAIL_ADDRESS,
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


# The name of a file is a path from the root of the repository, so it holds no
# home directory, and a row of digits in it is a version or a moment. An
# address in it is read without the extension of the file, which is no part
# of a domain: an image for a sharp screen has an at sign before `2x.png`.
FILE_NAME_RULES: tuple[Rule, ...] = (
    Rule(
        name="email address in a file name",
        advice="Rename the file",
        pattern=EMAIL_ADDRESS,
        is_allowed=lambda match: email_is_allowed(match.group(0)),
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

    A finding names its file. Where the output can end in a log, a file name
    that holds a private term is withheld.
    """
    for path, number, text in added_lines(diff):
        named = any(rule.pattern.search(path) for rule in private)
        shown = WITHHELD_NAME if withhold_private_names and named else path
        yield from scan_lines(
            prefix + shown, [(number, text)], rules_for_path(path, generic, private)
        )


def scan_added_name(location: str, path: str) -> Iterator[Finding]:
    """Check the name of a file that a change adds, without the extension of the file."""
    name = path[: len(path) - len(Path(path).suffix)]
    yield from scan_lines(location, [(1, name)], FILE_NAME_RULES)


COMMENT_PREFIX = "#"
SCISSORS = "# ------------------------ >8 ------------------------"


IDENTITY_TRAILER = re.compile(r"^[A-Za-z]+(?:-[A-Za-z]+)*-by: .+ <[^<>\s]+>$", re.IGNORECASE)


# Git gives a hook this value in GIT_EDITOR when it opened no editor for the
# message, as with `git commit -m`. It then stores every line as written. A
# comment and what follows the scissors line are removed from a message that
# was edited, and from no other.
EDITOR_VARIABLE = "GIT_EDITOR"
NO_EDITOR = ":"
# The lines with which the template of git names the author and the committer.
TEMPLATE_IDENTITY = re.compile(r"^#\s*(?:Author|Committer):\s+.+ <[^<>\s]+>$")


def stored_lines(message: str) -> Iterator[tuple[int, str]]:
    """Yield every line of a message that git stores as it is written.

    Skipped: identity trailers, which name contributors by intent.
    """
    for number, line in enumerate(message.splitlines(), start=1):
        if IDENTITY_TRAILER.match(line.strip()) is None:
            yield number, line


def edited_lines(message: str) -> Iterator[tuple[int, str, bool]]:
    """Yield the lines of a message that git opened its editor for, and whether each is a comment.

    Skipped: everything below the scissors line, which is the diff of the
    staged changes, and identity trailers.
    """
    for number, line in stored_lines(message):
        if line.rstrip() == SCISSORS:
            return
        yield number, line, line.startswith(COMMENT_PREFIX)


def scan_message(
    location: str,
    message: str,
    generic: Sequence[Rule],
    private: Sequence[Rule],
    *,
    edited: bool = False,
) -> Iterator[Finding]:
    """Check a commit message. A message that was not edited is read whole.

    Git removes the comments of an edited message, unless it is told to keep
    them. They are read for personal information all the same. The rules of
    a message are left out there: a comment of the template of git names
    branches and files, and is no narration.
    """
    everything = [*private, *generic, *MESSAGE_RULES]
    if not edited:
        yield from scan_lines(location, stored_lines(message), everything)
        return
    for number, line, is_comment in edited_lines(message):
        if not is_comment:
            yield from scan_lines(location, [(number, line)], everything)
        elif TEMPLATE_IDENTITY.match(line.rstrip()) is None:
            yield from scan_lines(location, [(number, line)], [*private, *generic])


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
# The names of the files that a change adds. A renamed file is an added one.
ADDED_NAMES = ("--name-only", "--diff-filter=A", "--no-renames", "-z")


def check_staged(generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    findings = list(scan_diff(git("diff", "--cached", *DIFF_OPTIONS), "", generic, private))
    paths = git("diff", "--cached", "--name-only", "-z").split("\0")
    for path in filter(None, paths):
        findings.extend(scan_lines(f"{path} (file name)", [(1, path)], private))
    for path in filter(None, git("diff", "--cached", *ADDED_NAMES).split("\0")):
        findings.extend(scan_added_name(f"{path} (file name)", path))
    return findings


def check_message(path: Path, generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    message = path.read_text(encoding="utf-8", errors="replace")
    edited = os.environ.get(EDITOR_VARIABLE) != NO_EDITOR
    return list(scan_message("commit message", message, generic, private, edited=edited))


def check_range(revisions: str, generic: Sequence[Rule], private: Sequence[Rule]) -> list[Finding]:
    """Check every commit in a revision range: content, file names and message.

    What this prints can end in a log, so no finding shows a file name that holds a
    private term.
    """
    return check_commits(git("rev-list", "--reverse", revisions).split(), generic, private)


def check_commits(
    commits: Iterable[str], generic: Sequence[Rule], private: Sequence[Rule]
) -> list[Finding]:
    """Check each commit: content, file names and message.

    A merge is read as the change it makes to its first parent.
    """
    findings: list[Finding] = []
    for commit in commits:
        short = commit[:10]
        message = git("show", "-s", "--format=%B", commit)
        findings.extend(scan_message(f"message of {short}", message, generic, private))
        diff = git("show", "--format=", MERGE_DIFF, *DIFF_OPTIONS, commit)
        findings.extend(scan_diff(diff, f"{short}:", generic, private, withhold_private_names=True))
        # The files that the commit adds or changes. A removed file has no name to check.
        names = git("show", "--format=", MERGE_DIFF, "--name-only", "--diff-filter=d", "-z", commit)
        for path in filter(None, names.split("\0")):
            findings.extend(scan_lines(f"{short} (file name)", [(1, path)], private))
        added = git("show", "--format=", MERGE_DIFF, *ADDED_NAMES, commit)
        # A name with a finding is itself the personal detail, so it is withheld.
        for path in filter(None, added.split("\0")):
            findings.extend(scan_added_name(f"{short}:{WITHHELD_NAME} (file name)", path))
    return findings


# --- Push -------------------------------------------------------------------

ZERO_OBJECT_NAME = re.compile(r"0+")
OBJECT_NAME = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
PUSH_LINE_FIELDS = 4


@dataclass(frozen=True)
class PushedRef:
    local_object: str
    remote_ref: str
    remote_object: str


def parse_push_lines(text: str) -> list[PushedRef]:
    """Read the lines that git writes to a pre-push hook.

    Each line is `<local ref> <local object> <remote ref> <remote object>`. A
    line that cannot be read is an error, so that no ref goes unchecked.
    """
    pushed: list[PushedRef] = []
    for number, line in enumerate(text.splitlines(), start=1):
        fields = line.split(" ")
        if len(fields) != PUSH_LINE_FIELDS or not all(fields):
            raise ConfigurationError(f"Line {number} of the push is not readable.")
        _, local_object, remote_ref, remote_object = fields
        for name in (local_object, remote_object):
            if OBJECT_NAME.fullmatch(name) is None:
                raise ConfigurationError(
                    f"Line {number} of the push has an unreadable object name."
                )
        pushed.append(PushedRef(local_object, remote_ref, remote_object))
    return pushed


def is_zero(object_name: str) -> bool:
    return ZERO_OBJECT_NAME.fullmatch(object_name) is not None


def exists_locally(object_name: str) -> bool:
    try:
        _ = git("cat-file", "-e", f"{object_name}^{{commit}}")
    except ConfigurationError:
        return False
    return True


def new_commits(pushed: PushedRef, remote: str) -> list[str]:
    """Return the commits that a push of one ref publishes, oldest first.

    The remote has the commits behind its current object. When this
    repository lacks that object, or the ref is new, the commits behind the
    remote-tracking refs of the remote are left out and every other commit is
    read. A merge is listed with the commits of the branch it merges.
    """
    if not is_zero(pushed.remote_object) and exists_locally(pushed.remote_object):
        known = [pushed.remote_object]
    else:
        known = [f"--remotes={remote}"] if remote else []
    arguments = ["rev-list", "--reverse", pushed.local_object]
    if known:
        arguments += ["--not", *known]
    return git(*arguments).split()


def tag_messages(object_name: str) -> Iterator[str]:
    """Yield the message of each annotated tag that an object name leads to."""
    while git("cat-file", "-t", object_name).strip() == "tag":
        header, _, message = git("cat-file", "tag", object_name).partition("\n\n")
        yield message
        following = [line for line in header.splitlines() if line.startswith("object ")]
        if not following:
            raise ConfigurationError("A tag of the push names no object.")
        object_name = following[0].removeprefix("object ")


def check_push(
    text: str, remote: str, generic: Sequence[Rule], private: Sequence[Rule]
) -> list[Finding]:
    """Check what a push publishes: the new commits, the names of the refs and tag messages."""
    findings: list[Finding] = []
    commits: dict[str, None] = {}
    tags: dict[str, None] = {}
    for number, pushed in enumerate(parse_push_lines(text), start=1):
        if is_zero(pushed.local_object):
            continue  # A deletion publishes nothing.
        findings.extend(
            scan_lines("name of a remote ref", [(number, pushed.remote_ref)], [*private, *generic])
        )
        commits.update(dict.fromkeys(new_commits(pushed, remote)))
        tags[pushed.local_object] = None
    findings.extend(check_commits(commits, generic, private))
    for tag in tags:
        for message in tag_messages(tag):
            findings.extend(scan_message("message of a tag", message, generic, private))
    return findings


# --- Command line -----------------------------------------------------------


class Arguments(argparse.Namespace):
    """The parsed command line, typed so that no value is of an unknown type."""

    command: str = ""
    file: Path = Path()
    revisions: str = ""
    remote: str = ""
    url: str = ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="privacy_check", description="Reject personal information before it is public."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _ = commands.add_parser("staged", help="check the staged changes")
    message = commands.add_parser("message", help="check a commit message file")
    _ = message.add_argument("file", type=Path)
    revisions = commands.add_parser("range", help="check every commit in a revision range")
    _ = revisions.add_argument("revisions", help="for example origin/main..HEAD")
    push = commands.add_parser("push", help="check what a push publishes, read from standard input")
    _ = push.add_argument("remote", nargs="?", default="", help="name of the remote")
    _ = push.add_argument("url", nargs="?", default="", help="location of the remote")
    return parser


def run(arguments: Arguments) -> list[Finding]:
    private = load_private_terms(private_terms_path())
    if arguments.command == "staged":
        return check_staged(GENERIC_RULES, private)
    if arguments.command == "message":
        return check_message(arguments.file, GENERIC_RULES, private)
    if arguments.command == "range":
        return check_range(arguments.revisions, GENERIC_RULES, private)
    return check_push(sys.stdin.read(), arguments.remote, GENERIC_RULES, private)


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
