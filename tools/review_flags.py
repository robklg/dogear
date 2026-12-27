# SPDX-License-Identifier: GPL-3.0-or-later
"""Report what the maintainer reads first in a change.

Goal: the maintainer sees at once which parts of a pull request carry the
guarantees of the project. The report compares the working copy with the
revision at which it left a base, and flags five things:

* a change of a protected path. The protected paths are the paths of
  ``.claude/protected-paths.json`` as the base holds it, so a change cannot
  unprotect a path for itself;
* a change of a dependency manifest or a lockfile, where a new dependency
  enters;
* a protected test that lost a test, lost assertions or gained a skipped
  test;
* a stylesheet or a component of the browser app that leaves a convention of
  its look: ``.claude/rules/screens.md`` states them. The report has this
  section when such a file changed;
* a context file of more than ``CONTEXT_WORDS`` words, which a session reads
  in full. The report has this section when such a file changed.

The report is Markdown on standard output: ``make review-flags`` shows it,
and CI makes it the summary of a job. It informs and fails no check, so the
exit status is non-zero only when the comparison cannot be made.

The module uses the standard library only and runs on Python 3.9.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tools import privacy_check
from tools.agent_guard import PROTECTED_PATHS, groups_of, protected_patterns
from tools.context_lint import PYTHON_TEST, TYPESCRIPT_TEST, code_lines
from tools.files import committed_text
from tools.privacy_check import ConfigurationError

ADDED = "added"
CHANGED = "changed"
REMOVED = "removed"
KINDS = {"A": ADDED, "D": REMOVED}
SHORT_REVISION = 10

# The files that say what the project depends on: the packages of Python and
# of the browser app with their lockfiles, the base images and the pinned
# command-line tools.
DEPENDENCY_FILE_NAMES = frozenset(
    {"pyproject.toml", "uv.lock", "package.json", "package-lock.json", "Dockerfile"}
)
DEPENDENCY_FILES = frozenset({"tools/install_tools.py"})

PYTHON_TEST_NAME = re.compile(r"^\s*(?:async\s+)?def (test_\w+)", re.MULTILINE)
# `call_and_validate` is how Schemathesis checks an answer against the HTTP contract.
PYTHON_ASSERTION = re.compile(
    r"^\s*assert\b|\bself\.assert\w+\(|\bpytest\.raises\(|\.assert_\w+\(|\.call_and_validate\(",
    re.MULTILINE,
)
# The ways to keep a test from running, or from failing: of pytest, of unittest
# and of the module that holds the tests.
PYTHON_SKIP = re.compile(
    r"\bpytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.(?:skip|xfail|importorskip)\("
    r"|\bunittest\.(?:skip\w*|expectedFailure)\b|\bSkipTest\b|\.skipTest\("
    r"|^\s*__test__\s*=\s*False\b",
    re.MULTILINE,
)
PYTHON_COMMENT = "#"
TYPESCRIPT_TEST_NAME = re.compile(r"\b(?:test|it)(?:\.\w+)*\(\s*([\"'`])(.+?)\1")
# `expect`, and a helper of the tests that asserts: its name starts with `expect`,
# as `expectScore` of the flow tests. The line that defines a helper asserts nothing.
TYPESCRIPT_ASSERTION = re.compile(r"(?<!\bfunction )\bexpect(?:[A-Z]\w*)?(?:\.\w+)*\(")
# The same of Playwright and of Vitest.
TYPESCRIPT_SKIP = re.compile(
    r"\b(?:test|it|describe)\.(?:skip|skipIf|runIf|fixme|todo|fail|fails)\b"
    r"|\bx(?:test|it|describe)\("
)
TYPESCRIPT_COMMENTS = ("//", "/*")

# The look of the browser app: its stylesheets and its components.
LOOK_ROOT = "web/src/"
LOOK_SUFFIXES = (".css", ".tsx")
# The stylesheet that declares the tokens.
MAIN_STYLESHEET = "web/src/app.css"
# A stylesheet here holds the tokens of one further theme, apart from index.css.
FURTHER_THEMES = "web/src/themes/"
SCREENS = "web/src/components/"
SCREEN_PARTS = "web/src/components/ui/"
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
TOKEN_DECLARATION = re.compile(r"(?<![\w-])(--[\w-]+)\s*:\s*([^;{}]*)")
RAW_COLOUR = re.compile(
    r"(?<![\w&-])#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})(?![\w-])"
    r"|(?<![\w-])(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(",
    re.IGNORECASE,
)
# The `primary` prop of the screen frame, and a button of the variant `primary`.
PRIMARY_ACTION = re.compile(
    r"(?<![\w.-])primary=\{|(?<![\w.-])variant=(?:\"primary\"|\{[^}]*[\"']primary[\"'])"
)
HEX_COLOUR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)
BOTH_THEMES = re.compile(r"light-dark\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*\)")
THEMES = ("light", "dark")
# Up to this value a part of an sRGB colour is linear.
LINEAR_PART = 0.04045


@dataclass(frozen=True)
class Change:
    path: str
    kind: str  # ADDED, CHANGED or REMOVED


@dataclass(frozen=True)
class Weakening:
    """What a protected test lost between the base and now."""

    path: str
    removed_tests: tuple[str, ...]
    assertions_before: int
    assertions_after: int
    added_skips: int

    @property
    def removed_assertions(self) -> int:
        return max(0, self.assertions_before - self.assertions_after)


@dataclass(frozen=True)
class Pair:
    """Two colour tokens that meet on a screen, and the least contrast between them."""

    front: str
    back: str
    bound: float


TEXT_CONTRAST = 7
SHAPE_CONTRAST = 3
PAIRS = (
    Pair("--ink", "--paper", TEXT_CONTRAST),
    Pair("--quiet", "--paper", TEXT_CONTRAST),
    Pair("--alert", "--paper", TEXT_CONTRAST),
    Pair("--ink", "--soft", TEXT_CONTRAST),
    Pair("--quiet", "--soft", TEXT_CONTRAST),
    Pair("--on-accent", "--accent", TEXT_CONTRAST),
    Pair("--line", "--paper", SHAPE_CONTRAST),
    Pair("--focus", "--paper", SHAPE_CONTRAST),
)


@dataclass(frozen=True)
class Look:
    """What to look at in a change of the look of the browser app, one line for each flag."""

    lines: Sequence[str]


@dataclass(frozen=True)
class Contexts:
    """The context files that changed and hold more than a session should read, one line each."""

    lines: Sequence[str]


@dataclass(frozen=True)
class Flags:
    base: str
    protected: Sequence[Change]
    dependencies: Sequence[Change]
    weakenings: Sequence[Weakening]
    # None when no file of the look changed.
    look: Look | None = None
    # None when no context file changed.
    contexts: Contexts | None = None


@dataclass(frozen=True)
class Inventory:
    """The names of the tests in a file, and how many assertions and skipped tests it holds."""

    names: tuple[str, ...]
    assertions: int
    skips: int


def changes_of(name_status: str, untracked: str) -> list[Change]:
    """Read what `git diff --name-status -z` lists, and the files git does not track yet.

    Each status and each file name ends with a NUL character, so a name is
    read as it is, whatever characters it holds.
    """
    changes = [Change(path, ADDED) for path in untracked.split("\0") if path]
    fields = name_status.split("\0")
    for status, path in zip(fields[::2], fields[1::2]):
        changes.append(Change(path, KINDS.get(status[:1], CHANGED)))
    return sorted(changes, key=lambda change: change.path)


def moves_of(name_status: str) -> dict[str, str]:
    """Read what `git diff --name-status -z --diff-filter=R` lists: the old path of a moved file."""
    fields = name_status.split("\0")
    moves: dict[str, str] = {}
    at = 0
    while at + 2 < len(fields):
        moves[fields[at + 2]] = fields[at + 1]
        at += 3
    return moves


def is_protected(path: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return any(pattern.match(path) for pattern in patterns)


def protected_changes(
    changes: Sequence[Change], patterns: Sequence[re.Pattern[str]]
) -> list[Change]:
    return [change for change in changes if is_protected(change.path, patterns)]


def dependency_changes(changes: Sequence[Change]) -> list[Change]:
    return [
        change
        for change in changes
        if change.path in DEPENDENCY_FILES
        or PurePosixPath(change.path).name in DEPENDENCY_FILE_NAMES
    ]


def is_test(path: str) -> bool:
    return PYTHON_TEST.search(path) is not None or TYPESCRIPT_TEST.search(path) is not None


def is_protected_test(path: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    return is_test(path) and is_protected(path, patterns)


def without_comment_lines(path: str, text: str) -> str:
    """Return the lines of a test file that are code. A test in a comment does not run."""
    lines = text.splitlines()
    if path.endswith(".py"):
        kept = [line for line in lines if not line.lstrip().startswith(PYTHON_COMMENT)]
    else:
        kept = [
            line
            for _number, line, is_code in code_lines(lines)
            if is_code and not line.lstrip().startswith(TYPESCRIPT_COMMENTS)
        ]
    return "\n".join(kept)


def tests_of(path: str, text: str) -> Inventory:
    text = without_comment_lines(path, text)
    if path.endswith(".py"):
        names = tuple(PYTHON_TEST_NAME.findall(text))
        return Inventory(names, len(PYTHON_ASSERTION.findall(text)), len(PYTHON_SKIP.findall(text)))
    names = tuple(match.group(2) for match in TYPESCRIPT_TEST_NAME.finditer(text))
    assertions = len(TYPESCRIPT_ASSERTION.findall(text))
    return Inventory(names, assertions, len(TYPESCRIPT_SKIP.findall(text)))


def weakening(path: str, before: str, after: str) -> Weakening | None:
    """Compare a test file with what it was. Return None when it lost nothing.

    A test counts by its name, so a renamed test is a removed one. Assertions
    count by their number, so an assertion that moved or changed is not
    reported: the diff of the file shows it. A line that is a comment counts
    for nothing.
    """
    old, new = tests_of(path, before), tests_of(path, after)
    found = Weakening(
        path=path,
        removed_tests=tuple(sorted((Counter(old.names) - Counter(new.names)).elements())),
        assertions_before=old.assertions,
        assertions_after=new.assertions,
        added_skips=max(0, new.skips - old.skips),
    )
    lost = found.removed_tests or found.removed_assertions or found.added_skips
    return found if lost else None


# --- The look of the browser app ------------------------------------------------


def is_look(path: str) -> bool:
    return path.startswith(LOOK_ROOT) and path.endswith(LOOK_SUFFIXES) and not is_test(path)


def is_screen(path: str) -> bool:
    return path.startswith(SCREENS) and not path.startswith(SCREEN_PARTS)


def raw_colours(text: str) -> int:
    """Count the colours that are written where they are used, and not as a token."""
    return len(RAW_COLOUR.findall(TOKEN_DECLARATION.sub("", BLOCK_COMMENT.sub("", text))))


def primary_actions(text: str) -> int:
    return len(PRIMARY_ACTION.findall(BLOCK_COMMENT.sub("", text)))


def luminance(colour: str) -> float:
    """Return the relative luminance of a hex colour, as WCAG 2 defines it."""
    digits = colour[1:]
    if len(digits) == len("rgb"):
        digits = "".join(digit * 2 for digit in digits)
    red, green, blue = (int(digits[at : at + 2], 16) / 255 for at in (0, 2, 4))
    linear = [
        part / 12.92 if part <= LINEAR_PART else math.pow((part + 0.055) / 1.055, 2.4)
        for part in (red, green, blue)
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one: str, other: str) -> float:
    darker, lighter = sorted((luminance(one), luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


def themes_of(values: Sequence[str]) -> tuple[str, str] | None:
    """Return the colour of a token in the light and in the dark theme.

    Return None for a token that is not declared once, or with another value
    than hex colours.
    """
    if len(values) != 1:
        return None
    both = BOTH_THEMES.fullmatch(values[0])
    light, dark = (both.group(1), both.group(2)) if both else (values[0], values[0])
    return (light, dark) if HEX_COLOUR.fullmatch(light) and HEX_COLOUR.fullmatch(dark) else None


def theme_of_stylesheet(path: str) -> str | None:
    """Return the theme that a stylesheet of one further theme holds, or None for another file."""
    name = path.removeprefix(FURTHER_THEMES)
    if name in (path, "index.css") or not name.endswith(".css"):
        return None
    return name.removesuffix(".css")


def contrast_flags(stylesheet: str, pairs: Sequence[Pair], theme: str | None = None) -> list[str]:
    """Compare the colour tokens that a stylesheet declares.

    Without a theme the stylesheet holds the light and the dark one, else that theme alone.
    """
    themes = THEMES if theme is None else (theme,)
    meant = "each theme" if theme is None else f"the {theme} theme"
    declared: dict[str, list[str]] = {}
    for match in TOKEN_DECLARATION.finditer(BLOCK_COMMENT.sub("", stylesheet)):
        declared.setdefault(match.group(1), []).append(match.group(2).strip())
    if not declared:
        return []
    names = list(dict.fromkeys(name for pair in pairs for name in (pair.front, pair.back)))
    colours = {name: themes_of(declared.get(name, [])) for name in names}
    lines = [
        f"- {code(name)}: no single colour for {meant} that this report can read"
        for name in names
        if colours[name] is None
    ]
    for pair in pairs:
        front, back = colours[pair.front], colours[pair.back]
        if front is None or back is None:
            continue
        # A stylesheet of one theme has one colour for each token, which stands first.
        for name, one, other in zip(themes, front, back):
            ratio = contrast(one, other)
            if ratio < pair.bound:
                # Rounded down, so that a ratio below the bound never reads as the bound.
                shown = f"{math.floor(ratio * 100) / 100:.2f}:1, below {pair.bound:g}:1"
                lines.append(
                    f"- {code(pair.front)} on {code(pair.back)} in the {name} theme:"
                    f" contrast {shown}"
                )
    lines.extend(
        f"- {code(name)}: a colour that no pair compares"
        for name, values in declared.items()
        if name not in colours
        and any(BOTH_THEMES.match(value) or RAW_COLOUR.match(value) for value in values)
    )
    return lines


def look_of(
    changes: Sequence[Change], before: Callable[[str], str], now: Callable[[str], str]
) -> Look | None:
    """Compare the changed files of the look. Return None when there is none."""
    paths = [change.path for change in changes if is_look(change.path)]
    if not paths:
        return None
    lines: list[str] = []
    for path in paths:
        text = now(path)
        colours_before, colours_now = raw_colours(before(path)), raw_colours(text)
        if colours_now > colours_before:
            lines.append(
                f"- {code(path)}: {counted(colours_now, 'raw colour')} ({colours_before} before)"
            )
        actions = primary_actions(text) if is_screen(path) else 0
        if actions > 1:
            lines.append(f"- {code(path)}: {counted(actions, 'primary action')}")
        theme = theme_of_stylesheet(path)
        if path == MAIN_STYLESHEET or theme is not None:
            lines.extend(contrast_flags(text, PAIRS, theme))
    return Look(lines=tuple(lines))


# --- Context files -------------------------------------------------------------

# A session reads a context file in full. Above this size a file is a candidate for a split.
CONTEXT_WORDS = 1000
CONTEXT_NAMES = ("CLAUDE.md", "LANGUAGE.md")


def is_context(path: str) -> bool:
    return PurePosixPath(path).name in CONTEXT_NAMES


def contexts_of(changes: Sequence[Change], now: Callable[[str], str]) -> Contexts | None:
    """Flag the changed context files that are large. Return None when none changed."""
    paths = [change.path for change in changes if is_context(change.path)]
    if not paths:
        return None
    lines: list[str] = []
    for path in paths:
        words = len(now(path).split())
        if words > CONTEXT_WORDS:
            lines.append(
                f"- {code(path)}: {words} words; a session reads all of it;"
                " consider moving requirements to the directory of the code they govern"
            )
    return Contexts(lines=tuple(lines))


# --- Report -------------------------------------------------------------------


def code(text: str) -> str:
    """Show a name from the change as code on one line, so that it writes no Markdown of its own."""
    plain = "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode()
        for char in text.replace("\\", "\\\\")
    )
    return "`" + plain.replace("`", "'") + "`"


def counted(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def render_weakening(found: Weakening) -> str:
    parts: list[str] = []
    if found.removed_tests:
        names = ", ".join(code(name) for name in found.removed_tests)
        parts.append(f"{counted(len(found.removed_tests), 'test')} removed ({names})")
    if found.removed_assertions:
        parts.append(
            f"{counted(found.removed_assertions, 'assertion')} fewer"
            f" ({found.assertions_before} before, {found.assertions_after} now)"
        )
    if found.added_skips:
        parts.append(f"{counted(found.added_skips, 'test')} skipped")
    return f"- {code(found.path)}: {'; '.join(parts)}"


def section(heading: str, lines: Sequence[str]) -> list[str]:
    return [f"### {heading}", "", *(lines or ["None."]), ""]


def render(flags: Flags) -> str:
    compared = f"Compared with `{flags.base[:SHORT_REVISION]}`."
    lines = [
        "## Review flags",
        "",
        f"{compared} The flags inform the maintainer; they fail no check.",
        "",
        *section(
            "Protected paths",
            [f"- {code(change.path)} ({change.kind})" for change in flags.protected],
        ),
        *section(
            "Dependency manifests and lockfiles",
            [f"- {code(change.path)} ({change.kind})" for change in flags.dependencies],
        ),
        *section(
            "Tests and assertions removed from protected tests",
            [render_weakening(found) for found in flags.weakenings],
        ),
    ]
    if flags.look is not None:
        lines.extend(section("Look and UX of the browser app", flags.look.lines))
    if flags.contexts is not None:
        lines.extend(section("Context files", flags.contexts.lines))
    return "\n".join(lines).rstrip("\n") + "\n"


# --- Git ----------------------------------------------------------------------


def text_at(root: Path, revision: str, path: str) -> str:
    """Return a file as a revision holds it, or nothing when the revision has no such file."""
    return committed_text(root, revision, path) or ""


def text_now(root: Path, path: str) -> str:
    file = root / path
    return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""


def flags_against(base: str) -> Flags:
    """Compare the working copy with the revision at which it left the base."""
    root = Path(privacy_check.git("rev-parse", "--show-toplevel").strip())
    start = privacy_check.git("-C", str(root), "merge-base", base, "HEAD").strip()
    listed = privacy_check.git(
        "-C", str(root), "diff", "--name-status", "--no-renames", "-z", start
    )
    untracked = privacy_check.git(
        "-C", str(root), "ls-files", "--others", "--exclude-standard", "-z"
    )
    changes = changes_of(listed, untracked)
    # The look compares a moved file with what it held at its old path.
    moved = moves_of(
        privacy_check.git(
            "-C",
            str(root),
            "diff",
            "--name-status",
            "--find-renames",
            "--diff-filter=R",
            "-z",
            start,
        )
    )
    # A base without the list has no protected path.
    groups = groups_of(text_at(root, start, PROTECTED_PATHS.as_posix()) or "{}")
    patterns = protected_patterns(glob for group in groups for glob in group.paths)
    weakenings: list[Weakening] = []
    for change in changes:
        if is_protected_test(change.path, patterns):
            before, after = text_at(root, start, change.path), text_now(root, change.path)
            found = weakening(change.path, before, after)
            if found is not None:
                weakenings.append(found)
    return Flags(
        base=start,
        protected=protected_changes(changes, patterns),
        dependencies=dependency_changes(changes),
        weakenings=weakenings,
        look=look_of(
            changes,
            lambda path: text_at(root, start, moved.get(path, path)),
            lambda path: text_now(root, path),
        ),
        contexts=contexts_of(changes, lambda path: text_now(root, path)),
    )


# --- Command line -------------------------------------------------------------


class Arguments(argparse.Namespace):
    """The parsed command line, typed so that no value is of an unknown type."""

    base: str = ""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="review_flags", description="Report what the maintainer reads first in a change."
    )
    _ = parser.add_argument("base", help="the revision to compare with, for example main")
    arguments = parser.parse_args(argv, namespace=Arguments())
    try:
        flags = flags_against(arguments.base)
    except (ConfigurationError, ValueError) as error:
        print(f"review flags cannot be reported: {error}", file=sys.stderr)
        return 2
    print(render(flags), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
