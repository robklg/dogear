# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard an agent session against two oversights.

Goal: an agent does not skip the git hooks, and it asks the person before it
changes a protected path through the shell. The guard targets oversight; a
person stays free to decide.

Claude Code runs this module as a hook (see ``.claude/settings.json``):

* ``bash``: before a shell command. A command that skips the git hooks is
  denied. A command that writes to a protected path needs the person's
  confirmation. The protected paths are the ``Edit(...)`` entries of
  ``permissions.ask`` in ``.claude/settings.json``.
* ``stop``: before the agent ends its turn. When ``make check-fast`` fails,
  the agent continues with the failure in view.

The module uses the standard library only.
"""

from __future__ import annotations

import json
import posixpath
import re
import shlex
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import TypeGuard

SETTINGS = Path(".claude") / "settings.json"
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
EDIT_RULE = re.compile(r"^Edit\((.+)\)$")
REPORTED_LINES = 40


@dataclass(frozen=True)
class Decision:
    action: str  # "allow", "ask" or "deny", as Claude Code names them
    reason: str = ""


ALLOW = Decision("allow")


def protected_patterns(ask_rules: Sequence[str]) -> list[re.Pattern[str]]:
    """Turn the ``Edit(...)`` ask rules, which use gitignore syntax, into patterns."""
    patterns: list[re.Pattern[str]] = []
    for rule in ask_rules:
        match = EDIT_RULE.match(rule)
        if match is None:
            continue
        glob = match.group(1)
        anchored = glob.startswith("/")
        body = re.escape(glob.lstrip("/"))
        body = body.replace(r"\*\*/", "(?:.*/)?").replace(r"/\*\*", "/.*").replace(r"\*", "[^/]*")
        patterns.append(re.compile(f"^{body}$" if anchored else f"^(?:.*/)?{body}$"))
    return patterns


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


def as_repository_path(token: str) -> str:
    """Reduce a path as typed in any directory to a path from the root."""
    path = token
    while path.startswith(("./", "../")):
        path = path.split("/", 1)[1]
    return path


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
        return path[len(self.root) + 1 :] if path.startswith(self.root + "/") else path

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


def decide(
    command: str, patterns: Sequence[re.Pattern[str]], directory: str | None = None
) -> Decision:
    """Decide on a command of a session that is in a directory: the root of the repository,
    where the hook runs, unless the event of the hook names another.
    """
    asked: Decision | None = None
    place = Place(Path.cwd().as_posix()).moved_to(directory or "")
    for segment in segments_of(tokens_of(command)):
        if skips_git_hooks(segment):
            reason = (
                "This command skips the git hooks. They keep personal information out of"
                " the public repository. Commit through the hooks; when a hook rejects"
                " the commit, fix what it reports or ask the person."
            )
            return Decision("deny", reason)
        path = written_protected_path(segment, patterns, place)
        if path is not None and asked is None:
            reason = (
                f"This command changes {path}, a protected path. The person at the"
                " keyboard confirms changes to protected paths."
            )
            asked = Decision("ask", reason)
        place = place.after(segment)
    return asked or ALLOW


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


def ask_rules(settings: object) -> list[str]:
    rules = member(member(settings, "permissions"), "ask")
    if not is_json_array(rules):
        return []
    return [rule for rule in rules if isinstance(rule, str)]


def decision_on(event: object, patterns: Sequence[re.Pattern[str]]) -> Decision:
    """Decide on the command of a hook event, in the directory that the event names."""
    command = member(member(event, "tool_input"), "command")
    directory = member(event, "cwd")
    if not isinstance(command, str):
        return ALLOW
    return decide(command, patterns, directory if isinstance(directory, str) else None)


def before_bash(event: object) -> int:
    settings = parse_json(SETTINGS.read_text(encoding="utf-8") if SETTINGS.is_file() else "{}")
    decision = decision_on(event, protected_patterns(ask_rules(settings)))
    if decision.action != "allow":
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision.action,
                "permissionDecisionReason": decision.reason,
            }
        }
        print(json.dumps(output))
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


def before_stop(event: object) -> int:
    already_continued = member(event, "stop_hook_active") is True
    if already_continued or not has_changes():
        return 0
    doctor = subprocess.run(
        [sys.executable, "-m", "tools.doctor"], check=False, capture_output=True
    )
    if doctor.returncode != 0:
        # A missing prerequisite is the person's to repair, so the agent may stop.
        message = "The checks did not run: `make doctor` reports a missing prerequisite."
        print(json.dumps({"systemMessage": message}))
        return 0
    checks = subprocess.run(
        ["make", "check-fast"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    if checks.returncode == 0:
        return 0
    tail = "\n".join(checks.stdout.splitlines()[-REPORTED_LINES:])
    print(
        f"`make check-fast` fails. Fix the cause, or report it to the person when a test of"
        f" a protected path fails.\n{tail}",
        file=sys.stderr,
    )
    return 2


def main(arguments: Sequence[str] | None = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    hooks = {"bash": before_bash, "stop": before_stop}
    if len(arguments) != 1 or arguments[0] not in hooks:
        print(
            "usage: agent_guard bash|stop, with the hook event on standard input", file=sys.stderr
        )
        return 2
    event = parse_json(sys.stdin.read() or "{}")
    return hooks[arguments[0]](event)


if __name__ == "__main__":
    sys.exit(main())
