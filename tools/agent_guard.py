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


def is_protected(token: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    path = as_repository_path(token)
    return any(pattern.match(path) for pattern in patterns)


def skips_git_hooks(segment: Sequence[str]) -> bool:
    if "git" not in segment:
        return False
    if any(token.startswith(HOOKS_PATH_SETTING) for token in segment):
        return list(segment) != ["git", "config", HOOKS_PATH_SETTING, HOOKS_PATH]
    if "--no-verify" in segment:
        return True
    return "commit" in segment and any(SHORT_NO_VERIFY.match(token) for token in segment)


def written_protected_path(
    segment: Sequence[str], patterns: Sequence[re.Pattern[str]]
) -> str | None:
    redirect_targets = [
        target
        for operator, target in zip(segment, segment[1:])
        if operator in (">", ">>") and is_protected(target, patterns)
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
    return next((token for token in segment if is_protected(token, patterns)), None)


def decide(command: str, patterns: Sequence[re.Pattern[str]]) -> Decision:
    asked: Decision | None = None
    for segment in segments_of(tokens_of(command)):
        if skips_git_hooks(segment):
            reason = (
                "This command skips the git hooks. They keep personal information out of"
                " the public repository. Commit through the hooks; when a hook rejects"
                " the commit, fix what it reports or ask the person."
            )
            return Decision("deny", reason)
        path = written_protected_path(segment, patterns)
        if path is not None and asked is None:
            reason = (
                f"This command changes {path}, a protected path. The person at the"
                " keyboard confirms changes to protected paths."
            )
            asked = Decision("ask", reason)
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


def before_bash(event: object) -> int:
    command = member(member(event, "tool_input"), "command")
    if not isinstance(command, str):
        return 0
    settings = parse_json(SETTINGS.read_text(encoding="utf-8") if SETTINGS.is_file() else "{}")
    decision = decide(command, protected_patterns(ask_rules(settings)))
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


def before_stop(event: object) -> int:
    already_continued = member(event, "stop_hook_active") is True
    changed = subprocess.run(
        ["git", "status", "--porcelain"], check=False, capture_output=True, encoding="utf-8"
    ).stdout.strip()
    if already_continued or not changed:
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
