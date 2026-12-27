# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard an agent session against two oversights.

Goal: an agent does not skip the git hooks, and it knows what a protected
path guarantees at the moment it changes one. The guard steers the session
and prompts nobody: the maintainer reads a change of a protected path in the
review flags.

The protected paths are the groups of ``.claude/protected-paths.json``: globs
in gitignore syntax, and the note that a session gets when it changes a path
of the group.

Claude Code runs this module as a hook (see ``.claude/settings.json``):

* ``edit``: before an edit of a file. An edit of a protected path adds the
  note of its group to the context of the session.
* ``bash``: before a shell command. A command that skips the git hooks is
  denied. A command that writes to a protected path adds the same note.
* ``stop``: before the agent ends its turn. When ``make check-fast`` fails,
  the agent continues with the failure in view. The checks run when the
  working copy has changes, unless the checks of this state of it passed, run
  or were interrupted. ``make check-fast`` records its start and its end with
  ``started``, ``passed`` and ``failed``, so a run of ``make check`` counts.

The module uses the standard library only.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import TypeGuard

PROTECTED_PATHS = Path(".claude") / "protected-paths.json"
HOOKS_PATH_SETTING = "core.hooksPath"
HOOKS_PATH = "tools/githooks"
ACTIVATE_HOOKS = ["git", "config", HOOKS_PATH_SETTING, HOOKS_PATH]
# Git accepts the start of a long option as the option, when no other option starts with it.
NO_VERIFY = "--no-verify"
SHORTEST_NO_VERIFY = "--no-v"
# `git config` reads a setting when it gets a name and no value, or one of these.
CONFIG_READS = frozenset({"--get", "--get-all", "--get-regexp", "--list", "-l"})
CONFIG_READ_COMMANDS = frozenset({"get", "list"})
CONFIG_WRITES = frozenset({"--add", "--replace-all", "--unset", "--unset-all", "--edit", "-e"})
# The section of the hooks path. A section that is removed or renamed takes the setting along.
HOOKS_PATH_SECTION = HOOKS_PATH_SETTING.split(".", maxsplit=1)[0]
CONFIG_SECTION_CHANGES = frozenset(
    {"--remove-section", "--rename-section", "remove-section", "rename-section"}
)
CHANGE_DIRECTORY = frozenset({"cd", "pushd"})
# A redirection of output, with the file that it writes after it.
OUTPUT_REDIRECTIONS = frozenset({">", ">>", ">|", "&>", "&>>", ">&"})
REDIRECTIONS = OUTPUT_REDIRECTIONS | {"<", "<<", "<<<", "<&", "<>"}
GIT_DIRECTORY_OPTION = "-C"
OPERATORS = frozenset({"&&", "||", ";", "|", "&", "(", ")"})
WRITE_COMMANDS = frozenset(
    {"rm", "mv", "cp", "chmod", "chown", "truncate", "tee", "patch", "install", "ln", "touch"}
)
IN_PLACE_EDITORS = frozenset({"sed", "perl"})
GIT_WRITES = frozenset({"checkout", "restore", "apply", "rm", "mv", "reset", "clean", "stash"})
SHORT_NO_VERIFY = re.compile(r"^-[a-zA-Z]*n[a-zA-Z]*$")
REPORTED_LINES = 40
# The first letter of a status entry of git that is followed by the earlier name of the file.
RENAMED_OR_COPIED = frozenset({"R", "C"})
# The file of a working copy in the directory for temporary files.
MEMORY_PREFIX = "dogear-fast-checks-"
# What became of the fast checks of one state of a working copy.
STARTED = "started"
PASSED = "passed"
FAILED = "failed"
OUTCOMES = frozenset({STARTED, PASSED, FAILED})
# Claude Code keeps the worktree of a session under this directory of the repository.
WORKTREE = re.compile(r"^\.claude/worktrees/[^/]+(?:/|$)")
# What a session reads when a check fails. `make test-contract` and
# `make test-flows` print the same line.
ADVICE = (
    "Change the code, and leave a test that existed before your change as it is."
    " When the code cannot pass it, stop and report to the person;"
    " the requirement skill changes a behaviour that a test states."
)


@dataclass(frozen=True)
class Decision:
    action: str  # "allow", "note" or "deny". A note allows the command.
    reason: str = ""  # Why the command is denied, or the note for the session.


ALLOW = Decision("allow")


def protected_patterns(globs: Iterable[str]) -> list[re.Pattern[str]]:
    """Turn globs in gitignore syntax into patterns."""
    patterns: list[re.Pattern[str]] = []
    for glob in globs:
        anchored = glob.startswith("/")
        body = re.escape(glob.lstrip("/"))
        body = body.replace(r"\*\*/", "(?:.*/)?").replace(r"/\*\*", "/.*").replace(r"\*", "[^/]*")
        patterns.append(re.compile(f"^{body}$" if anchored else f"^(?:.*/)?{body}$"))
    return patterns


@dataclass(frozen=True)
class Group:
    """Protected paths that guarantee one thing, and the note on a change of one of them."""

    paths: tuple[str, ...]
    note: str

    @property
    def patterns(self) -> list[re.Pattern[str]]:
        return protected_patterns(self.paths)


def tokens_of(command: str) -> list[str]:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return command.split()


def segments_of(tokens: Sequence[str]) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for token in tokens:
        if token in OPERATORS:
            segments.append([])
        else:
            segments[-1].append(token)
    return [segment for segment in segments if segment]


def in_working_copy(path: str) -> str:
    """Return a path from the root of its working copy.

    A path in the worktree of a session starts at the root of that worktree,
    so that a file there is protected as the same file of the repository is.
    """
    return WORKTREE.sub("", path)


def as_repository_path(token: str) -> str:
    """Reduce a path as typed in any directory to a path from the root."""
    path = token
    while path.startswith(("./", "../")):
        path = path.split("/", 1)[1]
    return in_working_copy(path)


def words_of(segment: Sequence[str]) -> list[str]:
    """Return a segment without its redirections: the operator, its file and its descriptor."""
    words: list[str] = []
    skip = False
    for token in segment:
        if token in REDIRECTIONS:
            if words and words[-1].isdigit():
                _ = words.pop()
            skip = True
        elif skip:
            skip = False
        else:
            words.append(token)
    return words


@dataclass(frozen=True)
class Place:
    """Where a command runs: the root of the repository, and the directory it is in."""

    root: str
    directory: str = ""

    def from_root(self, token: str) -> str:
        """Return a path as typed in the directory as a path from the root.

        A path outside the repository stays absolute, so it is no protected path.
        """
        path = posixpath.normpath(posixpath.join(self.root, self.directory, token))
        if path == self.root:
            return ""
        if not path.startswith(self.root + "/"):
            return path
        return in_working_copy(path[len(self.root) + 1 :])

    def moved_to(self, directory: str) -> Place:
        return Place(self.root, self.from_root(directory))

    def after(self, segment: Sequence[str]) -> Place:
        """Return the place after a segment: `cd` and `pushd` move it to their directory."""
        words = words_of(segment)
        if not words or words[0] not in CHANGE_DIRECTORY:
            return self
        directories = [word for word in words[1:] if not word.startswith("-")]
        return self.moved_to(directories[0]) if directories else self

    def of_git(self, segment: Sequence[str]) -> Place:
        """Return the place in which a git command of a segment runs: `git -C <directory>`."""
        place = self
        for option, directory in zip(segment, segment[1:]):
            if option == GIT_DIRECTORY_OPTION:
                place = place.moved_to(directory)
        return place


def is_protected(token: str, patterns: Sequence[re.Pattern[str]], place: Place) -> bool:
    """Whether a path is protected, read as typed and read from the directory of the command."""
    paths = (as_repository_path(token), place.from_root(token))
    return any(pattern.match(path) for pattern in patterns for path in paths)


def reads_configuration(segment: Sequence[str]) -> bool:
    """Whether a segment is a `git config` that reads a setting and writes none."""
    if list(segment[:2]) != ACTIVATE_HOOKS[:2]:
        return False
    arguments = segment[2:]
    if CONFIG_WRITES.intersection(arguments):
        return False
    if CONFIG_READS.intersection(arguments) or arguments[0] in CONFIG_READ_COMMANDS:
        return True
    return len([argument for argument in arguments if not argument.startswith("-")]) == 1


def removes_hooks_path_section(segment: Sequence[str]) -> bool:
    """Whether a segment is a `git config` that removes or renames the section of the hooks path."""
    arguments = segment[2:]
    return (
        list(segment[:2]) == ACTIVATE_HOOKS[:2]
        and bool(CONFIG_SECTION_CHANGES.intersection(arguments))
        and any(argument.lower() == HOOKS_PATH_SECTION for argument in arguments)
    )


def skips_git_hooks(segment: Sequence[str]) -> bool:
    if "git" not in segment:
        return False
    if removes_hooks_path_section(segment):
        return True
    # Git reads the name of a setting in any letter case.
    if any(token.lower().startswith(HOOKS_PATH_SETTING.lower()) for token in segment):
        return list(segment) != ACTIVATE_HOOKS and not reads_configuration(segment)
    if any(
        token.startswith(SHORTEST_NO_VERIFY) and NO_VERIFY.startswith(token) for token in segment
    ):
        return True
    return "commit" in segment and any(SHORT_NO_VERIFY.match(token) for token in segment)


def written_protected_path(
    segment: Sequence[str], patterns: Sequence[re.Pattern[str]], place: Place
) -> str | None:
    redirect_targets = [
        target
        for operator, target in zip(segment, segment[1:])
        if operator in OUTPUT_REDIRECTIONS and is_protected(target, patterns, place)
    ]
    if redirect_targets:
        return redirect_targets[0]
    writes = (
        bool(WRITE_COMMANDS.intersection(segment))
        or ("git" in segment and bool(GIT_WRITES.intersection(segment)))
        or (
            bool(IN_PLACE_EDITORS.intersection(segment))
            and any(token.startswith("-") and "i" in token for token in segment)
        )
    )
    if not writes:
        return None
    if "git" in segment:
        place = place.of_git(segment)
    return next((token for token in segment if is_protected(token, patterns, place)), None)


def written_group(
    segment: Sequence[str], groups: Sequence[Group], place: Place
) -> tuple[str, Group] | None:
    """Return the protected path that a segment writes, with its group."""
    for group in groups:
        path = written_protected_path(segment, group.patterns, place)
        if path is not None:
            return path, group
    return None


def place_of(directory: str | None) -> Place:
    """Return where a session is: the root of the repository, where the hook runs, unless
    the event of the hook names another directory.
    """
    return Place(Path.cwd().as_posix()).moved_to(directory or "")


def decide(command: str, groups: Sequence[Group], directory: str | None = None) -> Decision:
    """Decide on a command of a session that is in a directory. A denial wins over a note."""
    noted: Decision | None = None
    place = place_of(directory)
    for segment in segments_of(tokens_of(command)):
        if skips_git_hooks(segment):
            reason = (
                "This command skips the git hooks. They keep personal information out of"
                " the public repository. Commit through the hooks; when a hook rejects"
                " the commit, fix what it reports or ask the person."
            )
            return Decision("deny", reason)
        written = written_group(segment, groups, place)
        if written is not None and noted is None:
            path, group = written
            noted = Decision("note", f"This command changes {path}, a protected path. {group.note}")
        place = place.after(segment)
    return noted or ALLOW


def note_on_edit(event: object, groups: Sequence[Group]) -> str | None:
    """Return the note on the file that the edit of a hook event changes.

    None when the file is no protected path of the repository.
    """
    file_path = member(member(event, "tool_input"), "file_path")
    directory = member(event, "cwd")
    if not isinstance(file_path, str):
        return None
    path = place_of(directory if isinstance(directory, str) else None).from_root(file_path)
    if posixpath.isabs(path):
        return None
    for group in groups:
        if any(pattern.match(path) for pattern in group.patterns):
            return f"{path} is a protected path. {group.note}"
    return None


# --- Hook entry points --------------------------------------------------------


def parse_json(text: str) -> object:
    return json.loads(text)  # pyright: ignore[reportAny]


def is_json_object(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def is_json_array(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def member(value: object, key: str) -> object:
    """Return the member of a JSON object at a key; None when there is none."""
    return value.get(key) if is_json_object(value) else None


def groups_of(text: str) -> list[Group]:
    """Read a list of protected paths. What is no group of paths with a note is left out."""
    listed = member(parse_json(text), "groups")
    groups: list[Group] = []
    for entry in listed if is_json_array(listed) else []:
        paths, note = member(entry, "paths"), member(entry, "note")
        if is_json_array(paths) and isinstance(note, str):
            groups.append(Group(tuple(path for path in paths if isinstance(path, str)), note))
    return groups


def groups_now() -> list[Group]:
    """Read the list of the working copy.

    A list that is missing or is no JSON protects nothing, so that it fails no edit.
    """
    try:
        return groups_of(PROTECTED_PATHS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def decision_on(event: object, groups: Sequence[Group]) -> Decision:
    """Decide on the command of a hook event, in the directory that the event names."""
    command = member(member(event, "tool_input"), "command")
    directory = member(event, "cwd")
    if not isinstance(command, str):
        return ALLOW
    return decide(command, groups, directory if isinstance(directory, str) else None)


def print_note(note: str) -> None:
    """Add a note to the context of the session. The tool call goes on as it would without."""
    output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}}
    print(json.dumps(output))


def before_edit(event: object) -> int:
    note = note_on_edit(event, groups_now())
    if note is not None:
        print_note(note)
    return 0


def before_bash(event: object) -> int:
    decision = decision_on(event, groups_now())
    if decision.action == "deny":
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision.action,
                "permissionDecisionReason": decision.reason,
            }
        }
        print(json.dumps(output))
    elif decision.action == "note":
        print_note(decision.reason)
    return 0


def has_changes(directory: Path | None = None) -> bool:
    """Say whether the working copy differs from its last commit.

    A status that git cannot give counts as a change, so that the checks run.
    """
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=directory,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    return status.returncode != 0 or bool(status.stdout.strip())


def state_of(directory: Path | None = None) -> str | None:
    """Name the state of the working copy: its last commit and its changed files.

    Each changed file counts with its size and the time of its last change, so
    an edit gives another name. None when git cannot give the status.
    """
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=directory,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "-z"],
        cwd=directory,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    if status.returncode != 0:
        return None
    parts = [head.stdout.strip()]
    entries = iter(status.stdout.split("\0"))
    for entry in entries:
        if not entry:
            continue
        if entry[0] in RENAMED_OR_COPIED:
            # The next entry is the name that the file had before.
            _ = next(entries, None)
        path = (directory or Path()) / entry[3:]
        try:
            found = path.stat()
        except OSError:
            parts.append(f"{entry} gone")
        else:
            parts.append(f"{entry} {found.st_size} {found.st_mtime_ns}")
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def record_of(memory_directory: Path | None = None, working_copy: Path | None = None) -> Path:
    """Return the file that holds what became of the fast checks of a working copy.

    It holds one line, an outcome and the state that it is of. Each working copy
    has its own, so a worktree does not answer for another.
    """
    place = str((working_copy or Path.cwd()).resolve())
    name = hashlib.sha256(place.encode()).hexdigest()[:32]
    return (memory_directory or Path(tempfile.gettempdir())) / f"{MEMORY_PREFIX}{name}"


def recorded(record: Path) -> tuple[str, str] | None:
    """Return the outcome and the state of a record, or None where it holds none."""
    if not record.is_file():
        return None
    outcome, _, state = record.read_text(encoding="utf-8").partition(" ")
    return (outcome, state) if outcome in OUTCOMES and state else None


def mark(outcome: str, memory_directory: Path | None = None) -> None:
    """Record that the fast checks of the working copy started, passed or failed.

    `make check-fast` calls it, so the record also holds a run that the hook did
    not start. An end is recorded only of the state that the start was of: a
    file that changed during the checks was not checked.
    """
    state = state_of()
    if state is None:
        return
    record = record_of(memory_directory)
    if outcome != STARTED:
        earlier = recorded(record)
        if earlier is None or earlier[1] != state:
            return
    _ = record.write_text(f"{outcome} {state}", encoding="utf-8")


def before_stop(event: object, memory_directory: Path | None = None) -> int:
    already_continued = member(event, "stop_hook_active") is True
    if already_continued or not has_changes():
        return 0
    # A state whose checks passed, still run or were interrupted is left alone. One that
    # failed is checked again, so that the agent has the failure in view.
    state = state_of()
    if recorded(record_of(memory_directory)) in ((STARTED, state), (PASSED, state)):
        return 0
    doctor = subprocess.run(
        [sys.executable, "-m", "tools.doctor"], check=False, capture_output=True
    )
    if doctor.returncode != 0:
        # A missing prerequisite is the person's to repair, so the agent may stop.
        message = "The checks did not run: `make doctor` reports a missing prerequisite."
        print(json.dumps({"systemMessage": message}))
        return 0
    # `make check-fast` records its start and its end too. The hook does so around it, so
    # that a run that is interrupted before its first command is known as well.
    mark(STARTED, memory_directory)
    checks = subprocess.run(
        ["make", "check-fast"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    mark(PASSED if checks.returncode == 0 else FAILED, memory_directory)
    if checks.returncode == 0:
        return 0
    tail = "\n".join(checks.stdout.splitlines()[-REPORTED_LINES:])
    print(f"`make check-fast` fails. {ADVICE}\n{tail}", file=sys.stderr)
    return 2


def main(arguments: Sequence[str] | None = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    hooks = {"edit": before_edit, "bash": before_bash, "stop": before_stop}
    if len(arguments) == 1 and arguments[0] in OUTCOMES:
        # From `make check-fast`, which gives no event.
        mark(arguments[0])
        return 0
    if len(arguments) != 1 or arguments[0] not in hooks:
        print(
            "usage: agent_guard edit|bash|stop, with the hook event on standard input,"
            " or agent_guard started|passed|failed",
            file=sys.stderr,
        )
        return 2
    event = parse_json(sys.stdin.read() or "{}")
    return hooks[arguments[0]](event)


if __name__ == "__main__":
    sys.exit(main())
