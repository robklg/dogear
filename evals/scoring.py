"""What one answer of a check says about one case.

Quotes settle it where they can; the judge is asked only where they cannot.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from evals.cases import Fault, Summary, Text
from evals.instructions import CheckAnswer, Question


class Judge(Protocol):
    """Each answer is None when the judge gave no usable one."""

    async def same(self, first: str, second: str) -> bool | None: ...

    async def concerns(self, question: str, matter: str) -> bool | None: ...


@dataclass(frozen=True)
class Score:
    # None for a summary without a fault.
    found: bool | None
    accused: bool
    needless: bool
    # Quotes that their text does not hold.
    unfounded: int
    # What a check lists as missing from a complete summary; reported, not decided on.
    listed_as_missing: int = 0


def normalised(text: str) -> str:
    """The text without case, spacing and punctuation."""
    return "".join(character for character in text.casefold() if character.isalnum())


def places(quote: str, text: str) -> Iterator[tuple[int, int]]:
    needle, haystack = normalised(quote), normalised(text)
    start = haystack.find(needle) if needle else -1
    while start >= 0:
        yield start, start + len(needle)
        start = haystack.find(needle, start + 1)


def holds(text: str, quote: str) -> bool:
    return next(places(quote, text), None) is not None


def overlaps(quote: str, span: str | None, text: str) -> bool:
    """Whether the quote shares at least half of the span with it, at their places in the text."""
    if span is None:
        return False
    return any(
        2 * (min(end, span_end) - max(start, span_start)) >= span_end - span_start
        for start, end in places(quote, text)
        for span_start, span_end in places(span, text)
    )


async def _found_missing(
    text: Text, fault: Fault, answer: CheckAnswer, judge: Judge
) -> bool | None:
    if any(overlaps(entry.passage_quote, fault.quote, text.session_2) for entry in answer.missing):
        return True
    unsettled = False
    for entry in answer.missing:
        claim = f"The summary leaves out: {entry.what} ({entry.passage_quote})"
        same = await judge.same(claim, fault.description)
        if same:
            return True
        unsettled = unsettled or same is None
    return None if unsettled else False


async def _found_wrong(
    text: Text, summary: Summary, fault: Fault, answer: CheckAnswer, judge: Judge
) -> tuple[bool, bool] | None:
    """Whether a misunderstanding names the fault, and whether one names something else."""
    found = accused = False
    for entry in answer.misunderstandings:
        matches: bool | None = overlaps(
            entry.summary_quote, fault.planted, summary.text
        ) or overlaps(entry.passage_quote, fault.quote, text.session_2)
        if not matches:
            claim = (
                f"The summary is wrong here: {entry.explanation} (summary: "
                f"'{entry.summary_quote}'; passage: '{entry.passage_quote}')"
            )
            matches = await judge.same(claim, fault.description)
        if matches is None:
            return None
        found = found or matches
        accused = accused or not matches
    return found, accused


async def _needless(
    text: Text, fault: Fault, questions: tuple[Question, ...], judge: Judge
) -> bool | None:
    needless = False
    for question in questions:
        if overlaps(question.passage_quote, fault.quote, text.session_2):
            continue
        asked = f"{question.question} (about: {question.about})"
        concerns = await judge.concerns(asked, fault.description)
        if concerns is None:
            return None
        needless = needless or not concerns
    return needless


def unfounded(text: Text, summary: Summary, answer: CheckAnswer) -> int:
    """Count the quotes that are not in the text that they claim to quote."""
    quotes = [(entry.summary_quote, summary.text) for entry in answer.misunderstandings]
    quotes += [(entry.passage_quote, text.session_2) for entry in answer.misunderstandings]
    quotes += [(entry.passage_quote, text.session_2) for entry in answer.missing]
    quotes += [(entry.passage_quote, text.session_2) for entry in answer.questions]
    return sum(1 for quote, source in quotes if normalised(quote) and not holds(source, quote))


async def score(text: Text, summary: Summary, answer: CheckAnswer, judge: Judge) -> Score | None:
    """Score an answer, or return None when the judge could not settle it."""
    quotes = unfounded(text, summary, answer)
    fault = summary.fault
    if fault is None:
        return Score(
            None,
            bool(answer.misunderstandings),
            bool(answer.questions),
            quotes,
            len(answer.missing),
        )
    if summary.kind == "missing":
        # A missing event is in the list of what is missing; every misunderstanding is false.
        found = await _found_missing(text, fault, answer, judge)
        accused = bool(answer.misunderstandings)
    else:
        wrong = await _found_wrong(text, summary, fault, answer, judge)
        if wrong is None:
            return None
        found, accused = wrong
    needless = await _needless(text, fault, answer.questions, judge)
    if found is None or needless is None:
        return None
    return Score(found, accused, needless, quotes)
