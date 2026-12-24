"""The check whether a text runs on: its cases, its rule and a whole run on a scripted model."""

import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from dogear_worker.page_break_instructions import PageBreakAnswer
from evals.__main__ import Places, main
from evals.models import HAIKU, Reply, Request
from evals.page_break_decision import BreakStanding, choose, passes_raising, passes_withdrawing
from evals.page_breaks import (
    CHECKERS,
    CODE,
    Book,
    BreakCase,
    book_cases,
    by_code,
    evaluate_breaks,
    page_cases,
    pages_of,
)
from evals.session import Session
from evals.tests.story_samples import write_story

WORDS = [f"w{number}letters" for number in range(1000)]
TEXT = "\n\n".join(" ".join(WORDS[start : start + 90]) for start in range(0, 1000, 90))
BOOK = Book(name="sample", language="en", text=TEXT)
GOOD = BreakStanding(
    name="good",
    nexts=200,
    nexts_run_on=180,
    nexts_broken=0,
    gaps=100,
    gaps_broken=80,
    gaps_run_on=1,
    seconds=1.0,
    cost=0.001,
)


def words_of(pages: list[str]) -> list[str]:
    """The words of pages that follow each other, with a divided word put together."""
    return re.sub(r"-\n+", "", "\n".join(pages)).split()


def test_pages_hold_each_word_once_and_in_order() -> None:
    pages = pages_of(TEXT, size=120, offset=0)

    assert len(pages) == 8
    assert words_of(pages) == WORDS[:960]
    assert any(page.endswith("-") for page in pages)
    assert words_of(pages_of(TEXT, size=120, offset=60)) == WORDS[60:900]


def test_a_page_that_is_left_out_is_in_neither_text() -> None:
    pages = [f"page {number}" for number in range(8)]

    cases = page_cases(pages, "sample", "en")

    follows = [(case.first, case.second) for case in cases if case.left_out == 0]
    assert follows == [(f"page {n}", f"page {n + 1}") for n in range(7)]
    for case in cases:
        first, second = pages.index(case.first), pages.index(case.second)
        assert second - first - 1 == case.left_out
    assert {case.left_out for case in cases} == {0, 1, 2}


def test_a_book_gives_pages_of_two_sizes_from_two_places() -> None:
    cases = book_cases(BOOK)

    assert len({case.place for case in cases}) == len(cases)
    assert {len(words_of([case.first])) for case in cases} >= {120, 250}


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("She opened the", "door and saw", "runs_on"),
        ("She opened the win-", "dow and saw", "runs_on"),
        ("She opened the door.", "Then she saw", "unclear"),
        ("She opened the door.", "and saw", "unclear"),
        ("She opened the", "Then she saw", "unclear"),
        ("", "", "unclear"),
    ],
)
def test_code_alone_sees_an_unfinished_sentence(first: str, second: str, expected: str) -> None:
    assert by_code(first, second) == expected


def test_a_warning_is_withdrawn_by_a_check_within_both_limits() -> None:
    assert passes_withdrawing(replace(GOOD, nexts_run_on=140, gaps_run_on=5))
    assert not passes_withdrawing(replace(GOOD, nexts_run_on=139))
    assert not passes_withdrawing(replace(GOOD, gaps_run_on=6))


def test_a_warning_is_raised_by_a_check_within_both_limits() -> None:
    assert passes_raising(replace(GOOD, gaps_broken=50, nexts_broken=1))
    assert not passes_raising(replace(GOOD, gaps_broken=49))
    assert not passes_raising(replace(GOOD, nexts_broken=2))


def test_a_check_that_is_slow_or_has_no_cases_passes_nothing() -> None:
    for standing in (replace(GOOD, seconds=3.01), replace(GOOD, nexts=0), replace(GOOD, gaps=0)):
        assert not passes_withdrawing(standing)
        assert not passes_raising(standing)
    assert passes_withdrawing(replace(GOOD, seconds=3.0))


def names(standings: list[BreakStanding]) -> tuple[str | None, str | None]:
    choice = choose(standings)
    return (
        choice.withdrawing.name if choice.withdrawing else None,
        choice.raising.name if choice.raising else None,
    )


def test_one_check_that_passes_both_uses_serves_both() -> None:
    only_withdraws = replace(GOOD, name="withdraws", gaps_run_on=0, gaps_broken=0)

    assert names([only_withdraws, replace(GOOD, gaps_run_on=5)]) == ("good", "good")


def test_each_use_has_its_own_check_where_none_passes_both() -> None:
    withdraws = replace(GOOD, name="withdraws", nexts_broken=9)
    raises = replace(GOOD, name="raises", gaps_run_on=50)
    neither = replace(GOOD, name="neither", seconds=9.0)

    assert names([withdraws, raises, neither]) == ("withdraws", "raises")
    assert names([withdraws, neither]) == ("withdraws", None)
    assert names([neither]) == (None, None)
    assert names([]) == (None, None)


def test_the_fewest_wrong_answers_win_and_a_difference_of_one_is_a_tie() -> None:
    fewest = replace(GOOD, name="fewest", gaps_run_on=0)
    one_more = replace(GOOD, name="one more", nexts_run_on=190)
    two_more = replace(GOOD, name="two more", nexts_run_on=200, gaps_run_on=2)

    assert names([two_more, one_more, fewest]) == ("one more", "one more")
    faster = replace(fewest, name="faster", seconds=0.5)
    assert names([fewest, faster]) == ("faster", "faster")
    cheaper = replace(fewest, name="cheaper", cost=0.0001)
    assert names([fewest, cheaper]) == ("cheaper", "cheaper")


class Scripted:
    """Knows the right answer of each case, apart from what `wrong` gives."""

    def __init__(self, wrong: Callable[[Request, BreakCase], Reply | None]) -> None:
        self.cases: list[BreakCase] = book_cases(BOOK)
        self.wrong: Callable[[Request, BreakCase], Reply | None] = wrong

    async def ask(self, request: Request) -> Reply:
        case = next(
            case
            for case in self.cases
            if case.first in request.content and case.second in request.content
        )
        answer = "does_not" if case.left_out else "runs_on"
        text = PageBreakAnswer(answer=answer).model_dump_json()
        return self.wrong(request, case) or Reply("ok", text, request.model, "end_turn", 700, 50)


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_that_is_missing_is_not_a_wrong_one(tmp_path: Path) -> None:
    def cut(request: Request, case: BreakCase) -> Reply | None:
        is_first = case.place == book_cases(BOOK)[0].place
        return Reply("cut") if request.model == HAIKU and is_first else None

    session = Session(Scripted(cut), tmp_path, 100)
    results = await evaluate_breaks(session, book_cases(BOOK))

    standings = {held.name: held for held in results.standings()}
    assert standings["haiku, low"].nexts == standings["sonnet, low"].nexts - 1
    assert standings["haiku, low"].nexts_run_on == standings["haiku, low"].nexts
    assert results.unanswered("haiku, low") == 1
    assert standings[CODE.name].gaps_broken == 0


@pytest.mark.requirement("EVAL-002")
async def test_a_check_with_too_few_answers_takes_no_part(tmp_path: Path) -> None:
    def silent(request: Request, _: BreakCase) -> Reply | None:
        return Reply("cut") if request.model == HAIKU else None

    results = await evaluate_breaks(Session(Scripted(silent), tmp_path, 100), book_cases(BOOK))

    chosen = results.choice()
    assert chosen is not None
    assert chosen.withdrawing is not None
    assert chosen.withdrawing.name.startswith("sonnet")


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_its_bound_stops_reports_and_chooses_nothing(tmp_path: Path) -> None:
    def right(_request: Request, _case: BreakCase) -> Reply | None:
        return None

    session = Session(Scripted(right), tmp_path, 0.05)

    results = await evaluate_breaks(session, book_cases(BOOK))

    assert results.stopped
    assert results.spent <= 0.05
    assert results.choice() is None


def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    class RunsOn:
        async def ask(self, request: Request) -> Reply:
            return Reply("ok", '{"answer": "runs_on"}', request.model, "end_turn", 700, 50)

    _ = write_story(tmp_path / "stories")

    status = main(
        ["--set", "breaks", "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: RunsOn(),
        Places(runs=tmp_path / "out", stories=tmp_path / "stories"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report in capsys.readouterr().out
    assert all(checker.name in report for checker in CHECKERS)
