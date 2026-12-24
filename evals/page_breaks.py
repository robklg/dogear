"""The check whether a text runs on from page to page: its cases, and a run.

A text is cut into pages at any word, as a book does. A case is two of them:
the next page, or a later one, with one page or two left out.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import groupby
from textwrap import fill
from typing import Literal

from dogear_worker.page_break_instructions import PAGE_BREAK, PageBreakAnswer, material_of
from evals.cases import Language
from evals.decision import taking_part
from evals.instructions import LANGUAGE_NAMES
from evals.models import HAIKU, SONNET, Effort, Request
from evals.page_break_decision import BreakChoice, BreakStanding, choose
from evals.run import mean
from evals.session import Row, Session, together

# The words of a page, in a book for young readers and in one for older ones.
SIZES = (120, 250)
LINE = 50
# One page end in this many divides its last word, where that is long enough.
DIVIDED = 3
SHORTEST_DIVIDED = 6
MAX_TOKENS = 2000

type BreakAnswer = Literal["runs_on", "does_not", "unclear"]


@dataclass(frozen=True)
class Checker:
    name: str
    # None: the code alone.
    model: str | None = None
    effort: Effort = "low"


CODE = Checker("code alone")
CHECKERS = (
    Checker("haiku, low", HAIKU, "low"),
    Checker("haiku, medium", HAIKU, "medium"),
    Checker("sonnet, low", SONNET, "low"),
    Checker("sonnet, medium", SONNET, "medium"),
)


@dataclass(frozen=True)
class Book:
    name: str
    language: Language
    text: str


@dataclass(frozen=True)
class BreakCase:
    # Where the break is: the book, the cut, and the numbers of both pages.
    place: str
    language: Language
    first: str
    second: str
    left_out: int


def printed(words: Sequence[tuple[int, str]]) -> str:
    """The words of a page, each with its paragraph, as printed lines."""
    return "\n\n".join(
        fill(" ".join(word for _, word in held), LINE, break_on_hyphens=False)
        for _, held in groupby(words, key=lambda word: word[0])
    )


def pages_of(text: str, *, size: int, offset: int) -> list[str]:
    """The whole pages of a text, from the word at `offset`."""
    paragraphs = enumerate(text.split("\n\n"))
    words = [(number, word) for number, held in paragraphs for word in held.split()][offset:]
    pages: list[str] = []
    rest: list[tuple[int, str]] = []
    for number, start in enumerate(range(0, len(words) - size + 1, size), start=1):
        page = rest + words[start : start + size]
        rest = []
        paragraph, last = page[-1]
        if number % DIVIDED == 0 and last.isalnum() and len(last) >= SHORTEST_DIVIDED:
            half = len(last) // 2
            page[-1] = (paragraph, last[:half] + "-")
            rest = [(paragraph, last[half:])]
        pages.append(printed(page))
    # The last page has no next one that could finish its word.
    if rest:
        pages[-1] = pages[-1].removesuffix("-") + rest[0][1]
    return pages


def page_cases(pages: Sequence[str], name: str, language: Language) -> list[BreakCase]:
    """Each page with the next, and with the one after one or two that are left out."""
    steps = [(first, 0) for first in range(len(pages))]
    steps += [(first, 1 + first % 2) for first in range(len(pages))]
    return [
        BreakCase(
            f"{name} {first + 1}-{first + left_out + 2}",
            language,
            pages[first],
            pages[first + left_out + 1],
            left_out,
        )
        for first, left_out in steps
        if first + left_out + 1 < len(pages)
    ]


def book_cases(book: Book) -> list[BreakCase]:
    return [
        case
        for size in SIZES
        for offset in (0, size // 2)
        for case in page_cases(
            pages_of(book.text, size=size, offset=offset),
            f"{book.name} {size}+{offset}",
            book.language,
        )
    ]


def by_code(first: str, second: str) -> BreakAnswer:
    """An unfinished sentence before a small letter runs on; the code sees no more."""
    end = first.rstrip("\"'”\N{RIGHT SINGLE QUOTATION MARK}») \n")
    unfinished = bool(end) and end[-1] not in ".!?…:"
    return "runs_on" if unfinished and second.lstrip()[:1].islower() else "unclear"


def request_of(checker: Checker, case: BreakCase) -> Request | None:
    if checker.model is None:
        return None
    content = material_of(case.first, case.second)
    instructions = PAGE_BREAK.format(book=LANGUAGE_NAMES[case.language])
    return Request(
        checker.model, checker.effort, instructions, content, PageBreakAnswer, MAX_TOKENS
    )


@dataclass(frozen=True)
class Checked:
    case: BreakCase
    # None: no usable answer.
    said: BreakAnswer | None
    seconds: float
    cost: float

    @property
    def wrong(self) -> bool:
        return self.said == ("runs_on" if self.case.left_out else "does_not")


def standing(name: str, checks: Sequence[Checked]) -> BreakStanding:
    held = [one for one in checks if one.said]
    nexts = [one.said for one in held if not one.case.left_out]
    gaps = [one.said for one in held if one.case.left_out]
    return BreakStanding(
        name=name,
        nexts=len(nexts),
        nexts_run_on=nexts.count("runs_on"),
        nexts_broken=nexts.count("does_not"),
        gaps=len(gaps),
        gaps_broken=gaps.count("does_not"),
        gaps_run_on=gaps.count("runs_on"),
        seconds=statistics.median([one.seconds for one in held]) if held else 0.0,
        cost=mean([one.cost for one in held]),
    )


@dataclass
class BreakResults:
    bound: float
    checks: dict[str, list[Checked]]
    spent: float = 0.0
    stopped: bool = False
    # What the service said to a request that it rejected.
    rejected: str = ""
    failures: list[Row] = field(default_factory=list)

    def standings(self) -> list[BreakStanding]:
        return [standing(name, checks) for name, checks in self.checks.items()]

    def unanswered(self, name: str) -> int:
        return sum(one.said is None for one in self.checks[name])

    def choice(self) -> BreakChoice | None:
        """Chosen on the cases that each check with enough answers has answered."""
        if self.stopped:
            return None
        answered = {
            name: {one.case.place for one in checks if one.said}
            for name, checks in self.checks.items()
        }
        names, common = taking_part(answered, max(map(len, self.checks.values()), default=0))
        return choose(
            [
                standing(name, [one for one in self.checks[name] if one.case.place in common])
                for name in names
            ]
        )


async def evaluate_breaks(session: Session, cases: Sequence[BreakCase]) -> BreakResults:
    async def check(checker: Checker, case: BreakCase) -> tuple[str, Checked]:
        request = request_of(checker, case)
        if request is None:
            return checker.name, Checked(case, by_code(case.first, case.second), 0.0, 0.0)
        row = await session.ask(checker.name, request)
        answer = row.parsed(PageBreakAnswer)
        said = answer.answer if answer else None
        return checker.name, Checked(case, said, row.seconds, row.cost)

    checkers = (CODE, *CHECKERS)
    # Case by case, so that a run that stops at its bound compares equals.
    done = await together([check(checker, case) for case in cases for checker in checkers])
    return BreakResults(
        bound=session.bound,
        checks={
            checker.name: [checked for name, checked in done if name == checker.name]
            for checker in checkers
        },
        spent=session.spent,
        stopped=session.stopped,
        rejected=session.rejected,
        failures=session.failures(),
    )
