# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the context files, the requirements and the domain vocabulary.

Goal: the requirements of the app live in the codebase and stay true. Each
``CLAUDE.md`` holds only what a session needs, every requirement is carried
by a test, every core flow by exactly one flow test in a file of its own,
and the code and the English texts of the browser app use the terms of
``LANGUAGE.md``. A rule under a ``.claude/rules`` directory loads for the
files it is scoped to, and for no other, and points at files that exist. A
skill under a ``.claude/skills`` directory is a file that Claude Code reads,
with a description by which a session finds it, and points at files that
exist.

Each finding names a file and a line. The exit status is non-zero when a
check fails. The module uses the standard library only.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tools.files import GENERATED, working_copy
from tools.privacy_check import ConfigurationError

ROOT_CONTEXT = "CLAUDE.md"
LANGUAGE_FILE = "LANGUAGE.md"
HTTP_CONTRACT = "api/openapi.yaml"

# A context file is read in full by every session that loads it, so it stays small. Its size is
# counted in words, which a line break does not change. A requirement and a term have a bound of
# their own: a file may hold as many as its code needs, and the prose around them has the budget.
WORD_BUDGETS = {"root": 600, "nested": 300, "language": 120, "rule": 400, "skill": 650}
STATEMENT_WORDS = 60
RATIONALE_WORDS = 40
TERM_WORDS = 50
ROOT_SECTIONS = ("Requirements", "Decisions", "Core flows", "Map", "Working rules")
NESTED_SECTIONS = ("Requirements", "Decisions")

IDENTIFIER = r"[A-Z]{2,8}-\d{3}"
REQUIREMENT_HEADING = re.compile(rf"^### ({IDENTIFIER}) \S")
# A core flow is a journey through the app that one flow test protects.
FLOW_PREFIX = "FLOW-"
FLOW_SECTION = "Core flows"
FLOW_LINE = re.compile(rf"^- ({FLOW_PREFIX}\d{{3}}) [A-Z].*\.$")
RATIONALE_PREFIX = "Rationale:"

# EARS, the Easy Approach to Requirements Syntax: one statement per requirement.
EARS_PATTERNS = (
    re.compile(r"^The .+ shall \S"),
    re.compile(r"^(?:When|While|Where) .+, (?:the|when|while) .+ shall \S"),
    re.compile(r"^If .+, then the .+ shall \S"),
)

# A context file says what holds now. What it said before belongs in git history.
HISTORY_WORDING = (
    re.compile(r"\bno longer\b", re.IGNORECASE),
    re.compile(r"\bpreviously\b", re.IGNORECASE),
    re.compile(r"\bformerly\b", re.IGNORECASE),
    re.compile(r"(?<!\bis )(?<!\bare )(?<!\bbe )(?<!\bbeen )\bused to\b", re.IGNORECASE),
    re.compile(r"\binstead of\b", re.IGNORECASE),
    re.compile(r"\bnot just\b", re.IGNORECASE),
    re.compile(r"\bwas changed\b", re.IGNORECASE),
    re.compile(r"\bas of\b", re.IGNORECASE),
    re.compile(r"\bdeprecated\b", re.IGNORECASE),
)

# Claude Code loads a rule when a session reads or edits a file that one of
# the globs of its frontmatter matches. A rule without them loads in every
# session, and so does a rule whose frontmatter Claude Code cannot read. A
# glob starts at the directory that holds `.claude`.
RULE_FILE = re.compile(r"^(?P<scope>(?:.*/)?)\.claude/rules/.+$")
RULE_SUFFIX = ".md"
CLAUDE_CODE_DIRECTORY = re.compile(r"(?:^|/)\.claude/")
# No scope names these files, so a glob that matches both matches every file.
ANY_FILE = ("file", "directory/file")
FRONTMATTER_FENCE = "---"
PATHS_FIELD = "paths:"
PATHS_ITEM = re.compile(r'^  - "([^"]+)"$')
# The closing fence follows the opening fence, the field and one glob or more.
EARLIEST_CLOSING_FENCE = 3
FRONTMATTER_FORM = (
    f'a rule starts with the paths it holds for: a line "{FRONTMATTER_FENCE}", a line'
    f' "{PATHS_FIELD}", a line \'  - "<glob>"\' for each glob and a line "{FRONTMATTER_FENCE}"'
)
# Claude Code reads a skill from the file SKILL.md of a directory of a
# `.claude/skills` directory. It shows the description to the model, which
# decides by it when to follow the skill, and a person runs the skill as a
# slash and the name of the directory. Claude Code reads the frontmatter as
# YAML. It drops every field when the YAML is malformed, and it ignores a
# field that it does not know, both without a message.
SKILLS_DIRECTORY = re.compile(
    r"^(?P<skills>(?:.*/)?\.claude/skills/)(?P<name>[^/]+)(?P<file>/.+)?$"
)
SKILL_FILE_NAME = "/SKILL.md"
SKILL_PLACE = ".claude/skills/<name>/SKILL.md"
SKILL_NAME = "name"
SKILL_DESCRIPTION = "description"
# The fields of a skill whose value fits on one line.
SKILL_FIELDS = (
    SKILL_NAME,
    SKILL_DESCRIPTION,
    "when_to_use",
    "argument-hint",
    "arguments",
    "disable-model-invocation",
    "user-invocable",
    "allowed-tools",
    "disallowed-tools",
    "model",
    "effort",
    "context",
    "agent",
    "background",
    "paths",
    "shell",
    "license",
    "compatibility",
)
SKILL_FIELD = re.compile(r"^([^\s:]+): (\S.*)$")
# Text that YAML reads as it stands: its start opens no quote, list, map,
# block, anchor or tag, and nothing in it starts a comment or a map.
PLAIN_VALUE = re.compile(r"""^(?![-?:,\[\]{}#&*!|>'"%@`])(?:(?!: | #).)*(?<!:)$""")
# The closing fence follows the opening fence and one field or more.
EARLIEST_SKILL_CLOSING_FENCE = 2
SKILL_FORM = (
    f'a skill starts with its frontmatter: a line "{FRONTMATTER_FENCE}", a line'
    f' "{SKILL_DESCRIPTION}: <what the skill does and when to use it>", a line'
    f' "<field>: <value>" for each other field and a line "{FRONTMATTER_FENCE}"'
)
GLOB_PART = re.compile(r"\*\*/|\*\*|\*|\?|\{[^{}]*\}|[^*?{]+|\{")
CODE_SPAN = re.compile(r"`([^`\s]+)`")

# A working spec for a change lives in the session or the pull request.
ARTIFACT_DIRECTORIES = ("spec", "specs", "plans", "docs", ".kiro", ".specify", "openspec")

PYTHON_TEST = re.compile(r"(?:^|/)(?:test_[^/]+|[^/]+_test)\.py$")
TYPESCRIPT_TEST = re.compile(r"\.(?:test|spec)\.tsx?$")
# A flow test drives the whole app through a browser. Playwright runs the
# files of this directory and no other.
FLOW_TEST = re.compile(r"^web/flows/[^/]+\.spec\.ts$")
FLOW_TEST_PLACE = "web/flows/<name>.spec.ts"
# A test that Playwright runs on every run: no comment, no skipped test, no
# step and no group can stand in for it.
FLOW_TEST_TITLE = re.compile(r"^test\([\"'`]")
# A test of a file, in a group or not, with its title on the next line or not,
# and one that Playwright is told to skip, to run alone or to expect to fail.
TYPESCRIPT_TEST_CALL = re.compile(
    r"^\s*(?:test\(\s*(?:[\"'`]|$)|test\.(?:only|skip|fixme|fail)\(\s*[\"'`])"
)
QUOTES = ("'", '"', "`")
BLOCK_COMMENT = "*"
# The marker of a Python test: @pytest.mark.requirement("SES-003").
MARKER_NAME = ("pytest", "mark", "requirement")
PYTHON_TEST_FUNCTION = "test"
# A title starts with the IDs that the test carries, one or more.
LEADING_IDENTIFIER = re.compile(IDENTIFIER)
TYPESCRIPT_CARRIES = re.compile(
    rf"\b(?:test|it|describe)(?:\.\w+)*\(\s*[\"'`]((?:{IDENTIFIER}[ ,]+)*{IDENTIFIER})\b"
)

LANGUAGE_ENTRY = re.compile(r"^\*\*(.+?)\*\*: \S")
AVOID_LINE = re.compile(r"^_Avoid_: (.+)$")
TYPESCRIPT_DEFINITION = re.compile(
    r"\b(?:const|let|var|function|class|interface|type|enum)\s+([A-Za-z_$][\w$]*)"
    r"|^\s*([A-Za-z_$][\w$]*)\??\s*[:(]"
)
WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
# The catalog whose texts are in the language of the terms. A person reads
# these texts, so they use the terms of the domain as the code does.
ENGLISH_CATALOG = "web/src/messages/en.ts"


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


@dataclass(frozen=True)
class Requirement:
    identifier: str
    path: str
    line: int
    is_flow: bool


@dataclass(frozen=True)
class Carrier:
    """An ID at the start of a test title, or in the requirement marker on a Python test."""

    identifier: str
    path: str
    line: int
    # Whether the title is that of a test that Playwright runs as a flow test.
    is_flow_test: bool


@dataclass(frozen=True)
class AvoidedTerm:
    words: tuple[str, ...]
    term: str

    @property
    def text(self) -> str:
        return " ".join(self.words)


def read_lines(root: Path, path: str) -> list[str]:
    return (root / path).read_text(encoding="utf-8", errors="replace").splitlines()


def outside_code_blocks(lines: Sequence[str]) -> Iterator[tuple[int, str]]:
    in_code_block = False
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_code_block = not in_code_block
        elif not in_code_block:
            yield number, line


# --- Context files ------------------------------------------------------------


def prose_lines(lines: Sequence[str], *, terms: bool = False) -> Iterator[tuple[int, str]]:
    """The lines outside the requirements and, where `terms` is set, outside the terms.

    A requirement is a heading with an ID under the Requirements section, and the lines up to the
    next heading. A heading in a code block is an example, and counts as prose.
    """
    in_requirement = False
    in_term = False
    in_code_block = False
    section = ""
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_code_block = not in_code_block
        elif not in_code_block:
            if line.startswith("## "):
                section = line[3:].strip()
            if section == "Requirements" and REQUIREMENT_HEADING.match(line):
                in_requirement = True
            elif line.startswith("#"):
                in_requirement = False
        in_term = terms and (
            LANGUAGE_ENTRY.match(line) is not None or (in_term and bool(line.strip()))
        )
        if not in_requirement and not in_term:
            yield number, line


def check_size(
    path: str, lines: Sequence[str], budget: int, *, outside: str = "requirements"
) -> Iterator[Finding]:
    """Check the words outside the requirements, or outside the terms, against the budget."""
    count = 0
    for number, line in prose_lines(lines, terms=outside == "the terms"):
        count += len(line.split())
        if count > budget:
            message = (
                f"{count} words outside {outside}; the budget is {budget}."
                " Keep what a session acts on"
            )
            yield Finding(path, number, message)
            return


def check_context_file(path: str, lines: Sequence[str]) -> tuple[list[Requirement], list[Finding]]:
    is_root = path == ROOT_CONTEXT
    allowed = ROOT_SECTIONS if is_root else NESTED_SECTIONS
    requirements: list[Requirement] = []
    findings = list(check_size(path, lines, WORD_BUDGETS["root" if is_root else "nested"]))
    section = ""
    for number, line in outside_code_blocks(lines):
        if line.startswith("## "):
            section = line[3:].strip()
            if section not in allowed:
                message = f'section "{section}" is not allowed; use one of: {", ".join(allowed)}'
                findings.append(Finding(path, number, message))
        elif line.startswith("###"):
            match = REQUIREMENT_HEADING.match(line)
            if section != "Requirements" or match is None:
                message = (
                    "heading needs an ID and a title under Requirements, such as"
                    ' "### SES-003 Summary after a session"'
                )
                findings.append(Finding(path, number, message))
            elif match.group(1).startswith(FLOW_PREFIX):
                message = (
                    f"{match.group(1)} names a core flow, a line of the {FLOW_SECTION} section;"
                    " give the requirement another prefix"
                )
                findings.append(Finding(path, number, message))
            else:
                requirement = Requirement(match.group(1), path, number, is_flow=False)
                requirements.append(requirement)
                findings.extend(check_statement(requirement, lines))
        elif section == FLOW_SECTION and line.strip():
            match = FLOW_LINE.match(line)
            if match is None:
                message = (
                    "a core flow is one line with an ID and a sentence, such as"
                    f' "- {FLOW_PREFIX}002 A reader answers a quiz."'
                )
                findings.append(Finding(path, number, message))
            else:
                requirements.append(Requirement(match.group(1), path, number, is_flow=True))
    return requirements, findings


def check_statement(requirement: Requirement, lines: Sequence[str]) -> Iterator[Finding]:
    body: list[str] = []
    for line in lines[requirement.line :]:
        if line.startswith("#"):
            break
        body.append(line.strip())
    rationale_at = next(
        (index for index, line in enumerate(body) if line.startswith(RATIONALE_PREFIX)), None
    )
    name = requirement.identifier
    if rationale_at is None:
        message = f'{name} has no line that starts with "{RATIONALE_PREFIX}"; state the reason'
        yield Finding(requirement.path, requirement.line, message)
        return
    statement = " ".join(line for line in body[:rationale_at] if line)
    rationale = " ".join(line for line in body[rationale_at:] if line)
    for kind, text, bound, remedy in (
        ("statement", statement, STATEMENT_WORDS, "Split it into requirements."),
        ("rationale", rationale, RATIONALE_WORDS, "Shorten it."),
    ):
        count = len(text.split())
        if count > bound:
            message = f"{name}: {kind} of {count} words; at most {bound}. {remedy}"
            yield Finding(requirement.path, requirement.line, message)
    if not any(pattern.match(statement) for pattern in EARS_PATTERNS):
        message = (
            f"{name} is not an EARS statement; write it as"
            ' "The <part> shall ...", "When <event>, the <part> shall ...",'
            ' "While <state>, the <part> shall ...", "Where <feature>, the <part> shall ..."'
            ' or "If <fault>, then the <part> shall ..."'
        )
        yield Finding(requirement.path, requirement.line, message)


def check_history_wording(path: str, lines: Sequence[str]) -> Iterator[Finding]:
    for number, line in outside_code_blocks(lines):
        for pattern in HISTORY_WORDING:
            match = pattern.search(line)
            if match is not None:
                message = (
                    f'"{match.group(0).lower()}" describes history; state what holds now,'
                    " as if it were the first version"
                )
                yield Finding(path, number, message)


# --- Rules --------------------------------------------------------------------


def glob_expression(glob: str) -> str:
    """Translate a glob: * stays in one directory, ** crosses them, {a,b} is a or b."""
    parts: list[str] = []
    for match in GLOB_PART.finditer(glob):
        part = match.group(0)
        if part == "**/":
            parts.append("(?:.*/)?")
        elif part == "**":
            parts.append(".*")
        elif part == "*":
            parts.append("[^/]*")
        elif part == "?":
            parts.append("[^/]")
        elif part.startswith("{") and part.endswith("}"):
            choices = "|".join(glob_expression(choice) for choice in part[1:-1].split(","))
            parts.append(f"(?:{choices})")
        else:
            parts.append(re.escape(part))
    return "".join(parts)


def files_matching(glob: str, files: Sequence[str]) -> list[str]:
    """Return the files that a glob of Claude Code matches, from the root of the working copy."""
    anywhere = "" if "/" in glob else "(?:.*/)?"
    pattern = re.compile(anywhere + glob_expression(glob.lstrip("/")))
    return [file for file in files if pattern.fullmatch(file)]


def check_rule_scope(path: str, lines: Sequence[str], files: Sequence[str]) -> Iterator[Finding]:
    closing = lines.index(FRONTMATTER_FENCE, 1) if FRONTMATTER_FENCE in lines[1:] else 0
    if lines[:1] != [FRONTMATTER_FENCE] or closing < EARLIEST_CLOSING_FENCE:
        yield Finding(path, 1, FRONTMATTER_FORM)
        return
    if lines[1] != PATHS_FIELD:
        yield Finding(path, 2, FRONTMATTER_FORM)
        return
    for number, line in enumerate(lines[2:closing], start=3):
        item = PATHS_ITEM.match(line)
        if item is None:
            yield Finding(path, number, "write each glob of paths as '  - \"<glob>\"'")
        elif len(files_matching(item.group(1), ANY_FILE)) == len(ANY_FILE):
            message = (
                f'"{item.group(1)}" matches every file, so the rule loads in every session;'
                " name the files that the rule holds for"
            )
            yield Finding(path, number, message)
        elif not files_matching(item.group(1), files):
            message = f'"{item.group(1)}" matches no file, so the rule never loads'
            yield Finding(path, number, message)


def is_named(name: str, files: Sequence[str]) -> bool:
    """Whether a file, a directory or a glob with this name exists in the working copy."""
    directory = name.rstrip("/") + "/"
    return (
        name in files
        or any(file.startswith(directory) for file in files)
        or bool(files_matching("/" + name, files))
    )


def check_named_paths(path: str, lines: Sequence[str], files: Sequence[str]) -> Iterator[Finding]:
    """A rule and a skill point at files. A file that moved takes them along."""
    at_root = {file.split("/", 1)[0] for file in files}
    for number, line in outside_code_blocks(lines):
        for span in CODE_SPAN.finditer(line):
            name = span.group(1)
            if name.split("/", 1)[0] in at_root and not is_named(name, files):
                message = (
                    f'"{name}" names no file of the working copy; point at the file that'
                    " holds it now"
                )
                yield Finding(path, number, message)


def check_rule(
    path: str, scope: str, lines: Sequence[str], files: Sequence[str]
) -> Iterator[Finding]:
    """Check a rule of the directory `scope`. The paths in its text start at the root."""
    in_scope = [file[len(scope) :] for file in files if file.startswith(scope)]
    yield from check_size(path, lines, WORD_BUDGETS["rule"])
    yield from check_rule_scope(path, lines, in_scope)
    yield from check_named_paths(path, lines, files)


def check_rule_names(paths: Sequence[str]) -> Iterator[Finding]:
    for path in paths:
        if RULE_FILE.match(path) and not path.endswith(RULE_SUFFIX):
            message = (
                f"Claude Code loads a rule from a file that ends in {RULE_SUFFIX} and from no"
                " other; rename the file or move it out of the rules"
            )
            yield Finding(path, 1, message)


# --- Skills -------------------------------------------------------------------


def check_skill_frontmatter(path: str, name: str, lines: Sequence[str]) -> Iterator[Finding]:
    closing = lines.index(FRONTMATTER_FENCE, 1) if FRONTMATTER_FENCE in lines[1:] else 0
    if lines[:1] != [FRONTMATTER_FENCE] or closing < EARLIEST_SKILL_CLOSING_FENCE:
        yield Finding(path, 1, SKILL_FORM)
        return
    fields: list[str] = []
    for number, line in enumerate(lines[1:closing], start=2):
        field = SKILL_FIELD.match(line)
        if field is None:
            yield Finding(path, number, 'write a field as "<field>: <value>", on one line')
            continue
        fields.append(field.group(1))
        if field.group(1) not in SKILL_FIELDS:
            message = (
                f'"{field.group(1)}" is no field of a skill, and Claude Code ignores it'
                f" without a message; the fields are: {', '.join(SKILL_FIELDS)}"
            )
            yield Finding(path, number, message)
        elif PLAIN_VALUE.match(field.group(2)) is None:
            message = (
                "Claude Code reads the frontmatter as YAML and drops every field of a skill"
                " when one value is malformed; write the value as plain text on one line,"
                ' with a letter or "<" first, without ": " and " #", and without a colon last'
            )
            yield Finding(path, number, message)
        elif field.group(1) == SKILL_NAME and field.group(2) != name:
            message = (
                f'a person runs this skill as "/{name}", the name of its directory;'
                f' leave out the field, or write "{SKILL_NAME}: {name}"'
            )
            yield Finding(path, number, message)
    if SKILL_DESCRIPTION not in fields:
        message = (
            "the skill has no description, so no session knows when to follow it; add a"
            f' line "{SKILL_DESCRIPTION}: <what the skill does and when to use it>"'
        )
        yield Finding(path, 1, message)


def check_skill(
    path: str, name: str, lines: Sequence[str], files: Sequence[str]
) -> Iterator[Finding]:
    """Check the skill of the directory `name`. The paths in its text start at the root."""
    yield from check_size(path, lines, WORD_BUDGETS["skill"])
    yield from check_skill_frontmatter(path, name, lines)
    yield from check_named_paths(path, lines, files)


def check_skill_places(paths: Sequence[str]) -> Iterator[Finding]:
    """A file of a skills directory belongs to a directory that holds a skill."""
    places = [(path, SKILLS_DIRECTORY.match(path)) for path in paths]
    skills = {
        place.group("skills") + place.group("name")
        for _, place in places
        if place is not None and place.group("file") == SKILL_FILE_NAME
    }
    for path, place in places:
        if place is not None and place.group("skills") + place.group("name") not in skills:
            message = (
                f"Claude Code reads a skill from {SKILL_PLACE}, and this file is in no"
                " directory that holds one; write the skill in a file of that name, or move"
                " this file"
            )
            yield Finding(path, 1, message)


# --- Binding of requirements to tests -----------------------------------------


def open_after(line: str, state: str) -> str:
    """Return what a TypeScript line leaves open: a block comment, a template, or nothing."""
    index = 0
    while index < len(line):
        char, pair = line[index], line[index : index + 2]
        index += 1
        if not state and pair == "//":
            break
        if not state and pair == "/*":
            state, index = BLOCK_COMMENT, index + 1
        elif not state and char in QUOTES:
            state = char
        elif state == BLOCK_COMMENT and pair == "*/":
            state, index = "", index + 1
        elif state in QUOTES and char == "\\":
            index += 1
        elif state in QUOTES and char == state:
            state = ""
    return state if state in (BLOCK_COMMENT, "`") else ""


def code_lines(lines: Sequence[str]) -> Iterator[tuple[int, str, bool]]:
    """Yield each TypeScript line with whether it starts as code, outside a comment or a string."""
    state = ""
    for number, line in enumerate(lines, start=1):
        yield number, line, not state
        state = open_after(line, state)


def dotted_name(node: ast.expr) -> tuple[str, ...]:
    """Return the parts of a name such as pytest.mark.requirement, or nothing for other code."""
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        value = dotted_name(node.value)
        return (*value, node.attr) if value else ()
    return ()


def check_python_syntax(path: str, lines: Sequence[str]) -> Iterator[Finding]:
    """Report a Python file that does not parse: the lint reads no test and no name of it."""
    if not path.endswith(".py"):
        return
    try:
        _ = ast.parse("\n".join(lines))
    except SyntaxError as error:
        message = f"is no Python that parses ({error.msg}); the lint reads none of its tests"
        yield Finding(path, error.lineno or 1, message)


def marked_identifiers(source: str) -> Iterator[tuple[str, int]]:
    """Yield the ID and the line of each requirement marker on a test of a Python file.

    The syntax tree holds the markers that pytest reads. A comment, a
    docstring and a string hold none, and a function that is no test runs
    as none.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return  # check_python_syntax reports a file that does not parse.
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith(PYTHON_TEST_FUNCTION):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or dotted_name(decorator.func) != MARKER_NAME:
                continue
            for argument in decorator.args:
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                    yield argument.value, decorator.lineno


def carried_identifiers(path: str, lines: Sequence[str]) -> Iterator[Carrier]:
    if PYTHON_TEST.search(path):
        for identifier, number in marked_identifiers("\n".join(lines)):
            yield Carrier(identifier, path, number, is_flow_test=False)
    elif TYPESCRIPT_TEST.search(path):
        in_flow_tests = FLOW_TEST.search(path) is not None
        for number, line, is_code in code_lines(lines):
            runs = in_flow_tests and is_code and FLOW_TEST_TITLE.match(line) is not None
            for match in TYPESCRIPT_CARRIES.finditer(line):
                for identifier in LEADING_IDENTIFIER.finditer(match.group(1)):
                    yield Carrier(identifier.group(0), path, number, is_flow_test=runs)


def check_carrier(carrier: Carrier, requirement: Requirement | None) -> Finding | None:
    """Return why this test cannot carry the ID, or None when it carries it."""
    name = carrier.identifier
    if requirement is None and name.startswith(FLOW_PREFIX):
        message = f"{name} is not a line of the {FLOW_SECTION} section of {ROOT_CONTEXT}"
    elif requirement is None:
        message = f"{name} is not defined in any {ROOT_CONTEXT} file"
    elif requirement.is_flow and not carrier.is_flow_test:
        message = (
            f"{name} is a core flow; only a flow test carries it, a line of {FLOW_TEST_PLACE}"
            " that starts with test( and the title"
        )
    else:
        return None
    return Finding(carrier.path, carrier.line, message)


def check_carried(requirement: Requirement, count: int) -> Finding | None:
    """Return what is wrong with the number of tests that carry the ID, or None."""
    name = requirement.identifier
    if requirement.is_flow and count == 0:
        message = (
            f"no flow test carries {name}; start a line of {FLOW_TEST_PLACE} with test("
            " and a title that starts with the ID"
        )
    elif requirement.is_flow and count > 1:
        message = f"{name} is carried by {count} tests; a core flow has exactly one"
    elif count == 0:
        message = (
            f'no test carries {name}; put the marker @pytest.mark.requirement("{name}") on a'
            " Python test function itself, where a marker of a class or of a module does not"
            " count, or start the title of a Vitest or Playwright test with the ID"
        )
    else:
        return None
    return Finding(requirement.path, requirement.line, message)


def check_shared_titles(carried: Sequence[Carrier]) -> Iterator[Finding]:
    """A flow test protects one core flow, so its title names one."""
    titles: dict[tuple[str, int], list[str]] = {}
    for carrier in carried:
        if carrier.is_flow_test and carrier.identifier.startswith(FLOW_PREFIX):
            titles.setdefault((carrier.path, carrier.line), []).append(carrier.identifier)
    for (path, line), names in titles.items():
        if len(names) > 1:
            message = (
                f"a flow test carries one core flow; this title names {' and '.join(names)}."
                " Write one test for each"
            )
            yield Finding(path, line, message)


def check_flow_test_file(path: str, lines: Sequence[str]) -> Iterator[Finding]:
    """A flow test file holds one test, so each test of the directory names what it protects."""
    if FLOW_TEST.search(path) is None:
        return
    tests = [
        number
        for number, line, is_code in code_lines(lines)
        if is_code and TYPESCRIPT_TEST_CALL.match(line) is not None
    ]
    for number in tests[1:]:
        message = (
            "a flow test file holds one test, and this is another; write it in a file of"
            f" its own, {FLOW_TEST_PLACE}, with a title that starts with the ID it carries"
        )
        yield Finding(path, number, message)


def check_binding(
    requirements: Sequence[Requirement], carried: Sequence[Carrier]
) -> Iterator[Finding]:
    defined: dict[str, Requirement] = {}
    for requirement in requirements:
        first = defined.setdefault(requirement.identifier, requirement)
        if first is not requirement:
            message = f"{requirement.identifier} is already defined in {first.path}"
            yield Finding(requirement.path, requirement.line, message)
    carrying_tests: dict[str, int] = {}
    for carrier in carried:
        finding = check_carrier(carrier, defined.get(carrier.identifier))
        if finding is None:
            carrying_tests[carrier.identifier] = carrying_tests.get(carrier.identifier, 0) + 1
        else:
            yield finding
    yield from check_shared_titles(carried)
    for requirement in defined.values():
        finding = check_carried(requirement, carrying_tests.get(requirement.identifier, 0))
        if finding is not None:
            yield finding


# --- Domain vocabulary --------------------------------------------------------


def check_term_sizes(lines: Sequence[str]) -> Iterator[Finding]:
    """A term is its line and the lines that follow it up to a blank line."""
    start = 0
    name = ""
    count = 0
    for number, line in enumerate([*lines, ""], start=1):
        entry = LANGUAGE_ENTRY.match(line)
        if entry is not None:
            start, name, count = number, entry.group(1), 0
        if not line.strip():
            if name and count > TERM_WORDS:
                message = f"{name}: term of {count} words; at most {TERM_WORDS}. Shorten it."
                yield Finding(LANGUAGE_FILE, start, message)
            name = ""
        elif name:
            count += len(line.split())


def check_language(lines: Sequence[str]) -> tuple[list[AvoidedTerm], list[Finding]]:
    avoided: list[AvoidedTerm] = []
    findings = list(check_size(LANGUAGE_FILE, lines, WORD_BUDGETS["language"], outside="the terms"))
    findings.extend(check_term_sizes(lines))
    term = ""
    for number, line in enumerate(lines, start=1):
        entry = LANGUAGE_ENTRY.match(line)
        avoid = AVOID_LINE.match(line)
        if entry is not None:
            term = entry.group(1)
        elif avoid is not None and term:
            avoided.extend(
                AvoidedTerm(tuple(text.lower().split()), term) for text in avoid.group(1).split(",")
            )
        elif line.strip() and not line.startswith("#") and term:
            message = (
                'not a term entry; write "**Term**: definition", then optionally'
                ' "_Avoid_: synonym, synonym"'
            )
            findings.append(Finding(LANGUAGE_FILE, number, message))
    return avoided, findings


def words_of(text: str) -> list[str]:
    return [match.group(0).lower() for match in WORD.finditer(text)]


def find_avoided(words: Sequence[str], avoided: Sequence[AvoidedTerm]) -> AvoidedTerm | None:
    singular = [word.removesuffix("s") for word in words]
    for term in avoided:
        size = len(term.words)
        for start in range(len(words) - size + 1):
            if term.words in (
                tuple(words[start : start + size]),
                tuple(singular[start : start + size]),
            ):
                return term
    return None


def python_definitions(source: str) -> Iterator[tuple[str, int]]:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name, node.lineno
        elif isinstance(node, ast.arg):
            yield node.arg, node.lineno
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            yield node.id, node.lineno
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            yield node.attr, node.lineno


def typescript_definitions(lines: Sequence[str]) -> Iterator[tuple[str, int]]:
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith(("import ", "//", "*", "/*")):
            continue
        for match in TYPESCRIPT_DEFINITION.finditer(line):
            yield match.group(1) or match.group(2), number


def catalog_lines(lines: Sequence[str]) -> Iterator[tuple[str, int]]:
    """Yield each line of a message catalog that is no comment: its keys and its texts.

    A text may be a template of several lines, so a line counts whole.
    """
    state = ""
    for number, line in enumerate(lines, start=1):
        is_line_comment = not state and line.lstrip().startswith("//")
        if state != BLOCK_COMMENT and not is_line_comment:
            yield line, number
        state = open_after(line, state)


def named_things(path: str, lines: Sequence[str]) -> Iterable[tuple[str, int]]:
    """Yield what a file names: its definitions, or every line of the HTTP contract
    and of the English catalog.
    """
    if path == HTTP_CONTRACT:
        return list(zip(lines, range(1, len(lines) + 1)))
    if path.startswith(GENERATED) or not path.endswith((".py", ".ts", ".tsx")):
        return []
    if path == ENGLISH_CATALOG:
        return list(catalog_lines(lines))
    if path.endswith(".py"):
        try:
            return list(python_definitions("\n".join(lines)))
        except SyntaxError:
            return []  # check_python_syntax reports a file that does not parse.
    return typescript_definitions(lines)


def check_avoided_terms(
    path: str, lines: Sequence[str], avoided: Sequence[AvoidedTerm]
) -> Iterator[Finding]:
    for name, number in named_things(path, lines):
        term = find_avoided(words_of(name), avoided)
        if term is not None:
            message = f'"{term.text}" is avoided; the term is "{term.term}" ({LANGUAGE_FILE})'
            yield Finding(path, number, message)


# --- Specification artifacts --------------------------------------------------


def check_artifact_directories(paths: Sequence[str]) -> Iterator[Finding]:
    for path in paths:
        if set(PurePosixPath(path).parts[:-1]) & set(ARTIFACT_DIRECTORIES):
            message = (
                "specifications and plans are not committed; a requirement lives in a"
                f" {ROOT_CONTEXT} file, a test or a check, and a working spec in .work/"
            )
            yield Finding(path, 1, message)


# --- All checks ---------------------------------------------------------------


def is_context_file(path: str) -> bool:
    name = PurePosixPath(path).name
    return name in (ROOT_CONTEXT, LANGUAGE_FILE) or (
        CLAUDE_CODE_DIRECTORY.search(path) is not None and path.endswith(".md")
    )


def lint(root: Path, paths: Sequence[str]) -> list[Finding]:
    findings = [
        *check_artifact_directories(paths),
        *check_rule_names(paths),
        *check_skill_places(paths),
    ]
    avoided: list[AvoidedTerm] = []
    if LANGUAGE_FILE in paths:
        avoided, language_findings = check_language(read_lines(root, LANGUAGE_FILE))
        findings.extend(language_findings)
    requirements: list[Requirement] = []
    carried: list[Carrier] = []
    for path in paths:
        if not path.endswith((".md", ".py", ".ts", ".tsx", ".yaml")):
            continue
        lines = read_lines(root, path)
        if PurePosixPath(path).name == ROOT_CONTEXT:
            found, context_findings = check_context_file(path, lines)
            requirements.extend(found)
            findings.extend(context_findings)
        if is_context_file(path):
            findings.extend(check_history_wording(path, lines))
        rule = RULE_FILE.match(path)
        if rule is not None and path.endswith(RULE_SUFFIX):
            findings.extend(check_rule(path, rule.group("scope"), lines, paths))
        skill = SKILLS_DIRECTORY.match(path)
        if skill is not None and skill.group("file") == SKILL_FILE_NAME:
            findings.extend(check_skill(path, skill.group("name"), lines, paths))
        findings.extend(check_python_syntax(path, lines))
        carried.extend(carried_identifiers(path, lines))
        findings.extend(check_flow_test_file(path, lines))
        findings.extend(check_avoided_terms(path, lines, avoided))
    findings.extend(check_binding(requirements, carried))
    return sorted(findings, key=lambda finding: (finding.path, finding.line))


def main() -> int:
    try:
        root, paths = working_copy()
    except ConfigurationError as error:
        print(f"context lint cannot run: {error}", file=sys.stderr)
        return 2
    findings = lint(root, paths)
    for finding in findings:
        print(finding.render(), file=sys.stderr)
    if findings:
        print(f"context lint: {len(findings)} findings.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
