"""The evaluation of basic questions: its cases, its requests, its rule and a run."""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from dogear_derived.tiers import ages_of
from dogear_domain.reading import quoted_words
from dogear_worker import rubrics
from dogear_worker.assessment import assess
from dogear_worker.check_format import Check, Question
from dogear_worker.ports import LlmProvider, ProviderUnavailable
from dogear_worker_contract.assessment import AssessmentRequest
from evals.__main__ import Places, main
from evals.basic_question_decision import (
    BasicStanding,
    check_passes,
    decides,
    failed_parts,
    gain,
    summary_shift,
)
from evals.basic_question_instructions import FromGist, Guesses
from evals.basic_question_report import render_basic_questions
from evals.basic_question_variants import PRESENT_BASIC, PRESENT_QUESTIONS
from evals.basic_questions import (
    CHECK_FILE,
    PASSAGES,
    WORDINGS,
    BasicResults,
    Passage,
    Wording,
    asking,
    evaluate_basic_questions,
    half_of,
    load_check,
    load_passages,
)
from evals.models import SONNET, Reply, Request
from evals.session import Session

CASES = load_passages(PASSAGES)
CHECKS = load_check(CHECK_FILE)
# Wordings of the worker that are its own, so no test depends on the wording of today.
WORKER_BASIC = "In basic_questions, write {basic} questions as the worker does.\n"
WORKER_QUESTIONS = "Write each as the worker does, in {own}, for a child {ages}. "
SETTLED_KEY = {one.question: one.answer for held in CHECKS.gists for one in held.questions}
GUESS_KEY = {one.question: one.answer for held in CHECKS.without_a_text for one in held.questions}
LETTERS = ("a", "b", "c")


@pytest.fixture
def own_wording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rubrics, "BASIC", WORKER_BASIC)
    monkeypatch.setattr(rubrics, "QUESTIONS", WORKER_QUESTIONS)


def tag(content: str, name: str) -> str:
    found = re.search(rf"<{name}>\n(.*?)\n</{name}>", content, re.DOTALL)
    assert found is not None
    return found[1]


def opening(half: str) -> str:
    return " ".join(half.split()[:8])


def case_of(request: Request) -> Passage:
    (found,) = [one for one in CASES if one.half_1 in request.content]
    return found


def numbered(content: str) -> list[tuple[str, list[str]]]:
    """Each question of a request of the answering model, with its options."""
    found: list[tuple[str, list[str]]] = []
    for block in tag(content, "questions").split("\n\n"):
        first, *options = block.split("\n")
        found.append((first.split(". ", 1)[1], [one.split(") ", 1)[1] for one in options]))
    return found


def of_check(request: Request) -> bool:
    if request.answer is Check:
        return False
    text = numbered(request.content)[0][0]
    return text in SETTLED_KEY or text in GUESS_KEY


def chosen(request: Request) -> list[str]:
    """Right on every question: the key of the check, else the option that starts with `right`."""
    letters: list[str] = []
    for text, options in numbered(request.content):
        key = SETTLED_KEY.get(text) or GUESS_KEY.get(text)
        letters.append(
            key
            or next(
                letter
                for letter, one in zip(LETTERS, options, strict=True)
                if one.startswith("right")
            )
        )
    return letters


def ok(request: Request, text: str) -> Reply:
    return Reply("ok", text, request.model, "end_turn", 1000, 500)


def reply_with(request: Request, letters: list[str]) -> Reply:
    entries = [{"number": number, "option": one} for number, one in enumerate(letters, start=1)]
    return ok(request, json.dumps({"questions": entries}))


type Change = Callable[[Request], Reply | None]


class Scripted:
    def __init__(
        self,
        change: Change = lambda _: None,
        quotes: Callable[[Passage, Request], tuple[str, ...]] | None = None,
        name: str = "Question",
    ) -> None:
        self.requests: list[Request] = []
        self.change: Change = change
        self.quotes: Callable[[Passage, Request], tuple[str, ...]] | None = quotes
        self.name: str = name
        self.written: int = 0

    def answer(self, request: Request) -> Check:
        """A usable answer, whose questions no other answer has."""
        case = case_of(request)
        self.written += 1
        quotes = (
            self.quotes(case, request)
            if self.quotes
            else (opening(case.half_1), opening(case.half_2), opening(case.half_1))
        )
        questions = tuple(
            Question(
                question=f"{self.name} {self.written}.{number}?",
                options=("right one", "wrong one", "another wrong one"),
                answer=0,
                passage_quote=quote,
            )
            for number, quote in enumerate(quotes)
        )
        return Check(
            misunderstandings=(), missing=(), basic_questions=questions, inferential_questions=()
        )

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        changed = self.change(request)
        if changed:
            return changed
        if request.answer is Check:
            return ok(request, self.answer(request).model_dump_json())
        return reply_with(request, chosen(request))


def answers_asked(model: Scripted) -> list[Request]:
    return [one for one in model.requests if one.answer is Check]


def ratings_asked(model: Scripted) -> list[Request]:
    return [one for one in model.requests if one.answer is not Check and not of_check(one)]


def wording_of(request: Request) -> Wording:
    held: list[Wording] = [
        wording
        for wording in WORDINGS
        for case in CASES
        for summarised in (False, True)
        if asking(case, wording, summarised=summarised) == request
    ]
    (found,) = held
    return found


async def no_pause(_: float) -> None:
    return None


async def run(tmp_path: Path, model: Scripted | None = None, bound: float = 100) -> BasicResults:
    session = Session(model or Scripted(), tmp_path, bound, pause=no_pause)
    return await evaluate_basic_questions(session, CASES, CHECKS)


# The cases.


def test_there_is_one_passage_for_each_language_and_kind_of_text() -> None:
    assert Counter((case.language, case.text) for case in CASES) == {
        (language, text): 1 for language in ("nl", "en") for text in ("tells", "informs", "argues")
    }
    assert Counter(case.tier for case in CASES) == {"starter": 2, "explorer": 2, "navigator": 2}
    assert Counter(case.summary_tells for case in CASES) == {"first": 3, "second": 3}


def test_the_passages_gists_and_summaries_are_within_their_lengths() -> None:
    for case in CASES:
        first, second = len(case.half_1.split()), len(case.half_2.split())
        starter = case.tier == "starter"
        assert (650 if starter else 800) <= first + second <= (850 if starter else 1100)
        assert abs(first - second) <= 0.2 * max(first, second)
        assert (100 if starter else 120) <= len(case.gist.split()) <= (150 if starter else 180)
        assert 4 * len(case.gist.split()) <= first + second
        assert 50 <= len(case.summary.split()) <= 90


def test_the_check_has_settled_and_open_questions_and_guesses_in_both_languages() -> None:
    assert [held.language for held in CHECKS.gists] == ["nl", "en"]
    for held in CHECKS.gists:
        assert Counter(one.answer == "none" for one in held.questions) == {True: 2, False: 2}
    assert Counter(held.language for held in CHECKS.without_a_text) == {"nl": 1, "en": 1}
    assert [len(held.questions) for held in CHECKS.without_a_text] == [2, 2]


# The requests.


class Recorder(LlmProvider):
    """A provider of the worker that keeps what it is asked, and answers nothing."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> ProviderUnavailable:
        self.asked.append((instructions, material))
        return ProviderUnavailable()


async def test_the_wording_worker_asks_as_the_worker_does() -> None:
    for case in CASES:
        for summarised in (False, True):
            request = case.request(summarised=summarised)
            provider = Recorder()

            _ = await assess(provider, request)

            measured = asking(case, "worker", summarised=summarised)
            assert provider.asked == [(measured.instructions, measured.content)]
            assert (measured.model, measured.effort, measured.max_tokens, measured.answer) == (
                rubrics.DEFAULT_MODEL,
                rubrics.EFFORT,
                rubrics.MAX_TOKENS,
                Check,
            )
            assert (request.basic_questions, request.inferential_questions) == (3, 0)
            assert (request.words, request.general_words, request.earlier) == ([], [], [])
            assert request.own_language == request.language == case.language
            assert (request.youngest, request.oldest) == ages_of(case.tier)
            assert request.summary == (case.summary if summarised else None)
            assert request.passage == [f"{case.half_1}\n\n{case.half_2}"]


@pytest.mark.usefixtures("own_wording")
def test_the_wording_present_differs_in_the_two_texts_of_assessment_5_alone() -> None:
    for case in CASES:
        for summarised in (False, True):
            present = asking(case, "present", summarised=summarised)
            worker = asking(case, "worker", summarised=summarised)
            request = case.request(summarised=summarised)
            own = {"nl": "Dutch", "en": "English"}[case.language]
            ages = rubrics.ages_of(request.youngest, request.oldest)
            fields = {"basic": 3, "own": own, "ages": ages}

            added = [one.format(**fields) for one in (WORKER_BASIC, WORKER_QUESTIONS)]
            before = [one.format(**fields) for one in (PRESENT_BASIC, PRESENT_QUESTIONS)]
            expected = worker.instructions
            for old, new in zip(added, before, strict=True):
                assert expected.count(old) == 1
                expected = expected.replace(old, new)
            assert present.instructions == expected
            assert replace(present, instructions=worker.instructions) == worker


def test_both_wordings_ask_the_same_where_the_worker_asks_as_assessment_5(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rubrics, "BASIC", PRESENT_BASIC)
    monkeypatch.setattr(rubrics, "QUESTIONS", PRESENT_QUESTIONS)

    for case in CASES:
        present = asking(case, "present", summarised=False)
        assert present == asking(case, "worker", summarised=False)


@pytest.mark.usefixtures("own_wording")
async def test_each_answer_is_asked_and_then_rated_twice(tmp_path: Path) -> None:
    model = Scripted()

    results = await run(tmp_path, model)

    answers = answers_asked(model)
    assert len(answers) == 72
    assert Counter(wording_of(one) for one in answers) == {"present": 36, "worker": 36}
    assert Counter(one.answer for one in ratings_asked(model)) == {FromGist: 72, Guesses: 72}
    for case in CASES:
        for wording in WORDINGS:
            with_it = asking(case, wording, summarised=True)
            without = asking(case, wording, summarised=False)
            summary = f"\n\n<summary>\n{case.summary}\n</summary>"
            assert with_it.content == without.content + summary
    for wording in WORDINGS:
        assert results.standing(wording) == BasicStanding(108, 108, 72, 72, 108, 36, 36)
        assert results.lacking(wording) == 0


@pytest.mark.usefixtures("own_wording")
async def test_a_rating_holds_the_gist_or_nothing_and_no_word_of_the_passage(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    for request in ratings_asked(model):
        assert (request.model, request.effort, request.max_tokens) == (SONNET, "low", 4000)
        gists = [case for case in CASES if case.gist in request.content]
        rest = request.content
        if request.answer is FromGist:
            assert len(gists) == 1
            assert re.findall(r"<(\w+)>", request.content) == ["remembered", "questions"]
            rest = rest.replace(gists[0].gist, "")
        else:
            assert not gists
            assert re.findall(r"<(\w+)>", request.content) == ["questions"]
        said = quoted_words(f"{request.instructions}\n{rest}".casefold())
        hidden = {"present", "worker", "summary", "tells", "informs", "argues", "marked"}
        assert not hidden & set(said)
        for case in CASES:
            for half in (case.half_1, case.half_2):
                assert opening(half) not in request.content
                assert not any(block in request.content for block in half.split("\n") if block)
        for _, options in numbered(request.content):
            assert sorted(options) == ["another wrong one", "right one", "wrong one"]


@pytest.mark.usefixtures("own_wording")
async def test_the_right_options_stand_in_more_than_one_place(tmp_path: Path) -> None:
    results = await run(tmp_path)

    places = {one.right for answer in results.answers for one in answer.questions}
    assert len(places) > 1


# The check of the answering model.


def wrong_in_check(settled: int = 0, guesses: int = 0) -> Change:
    """Answer the first questions of the check wrongly."""
    wrong = [*list(SETTLED_KEY)[:settled], *list(GUESS_KEY)[:guesses]]

    def changed(request: Request) -> Reply | None:
        if request.answer is Check or not of_check(request):
            return None
        letters = chosen(request)
        for place, (text, _) in enumerate(numbered(request.content)):
            if text in wrong:
                letters[place] = next(one for one in LETTERS if one != letters[place])
        return reply_with(request, letters)

    return changed


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("settled", "guesses", "passing"),
    [(1, 1, True), (2, 0, False), (0, 2, False)],
)
async def test_an_answering_model_that_fails_its_check_decides_nothing(
    tmp_path: Path, settled: int, guesses: int, *, passing: bool
) -> None:
    model = Scripted(wrong_in_check(settled, guesses))

    results = await run(tmp_path, model)

    assert check_passes(8 - settled, 4 - guesses) is passing
    assert results.check.passes is passing
    assert len(answers_asked(model)) == (72 if passing else 0)
    assert (results.decision() is not None) is passing
    report = render_basic_questions(results)
    assert f"{8 - settled} of 8" in report
    assert f"{4 - guesses} of 4" in report
    if not passing:
        assert "The answering model did not pass its check." in report


# The rule.

GOOD = BasicStanding(
    questions=108,
    followed=108,
    without_story_questions=72,
    followed_without_story=72,
    guessed=36,
    answers=36,
    usable=36,
)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("worker", "present", "expected"),
    [
        (GOOD, GOOD, ()),
        (replace(GOOD, followed=76), GOOD, ()),
        (replace(GOOD, followed=75), GOOD, ("followed",)),
        (replace(GOOD, followed_without_story=51), GOOD, ()),
        (replace(GOOD, followed_without_story=50), GOOD, ("followed without a story",)),
        (replace(GOOD, guessed=54), replace(GOOD, guessed=54), ()),
        (replace(GOOD, guessed=55), replace(GOOD, guessed=55), ("guessed",)),
        (replace(GOOD, guessed=46), GOOD, ()),
        (replace(GOOD, guessed=47), GOOD, ("guessed against present",)),
        (replace(GOOD, usable=33), GOOD, ()),
        (replace(GOOD, usable=32), GOOD, ("usable",)),
    ],
)
def test_each_part_of_the_rule_has_its_limit(
    worker: BasicStanding, present: BasicStanding, expected: tuple[str, ...]
) -> None:
    assert failed_parts(worker, present) == expected


@pytest.mark.requirement("EVAL-002")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    none = BasicStanding(0, 0, 0, 0, 0, 0, 0)

    assert failed_parts(none, none) == (
        "followed",
        "followed without a story",
        "guessed",
        "guessed against present",
        "usable",
    )
    assert gain(none, GOOD) == "not shown"
    assert summary_shift((0, 0), (1, 2)) == "not shown"


@pytest.mark.requirement("EVAL-002")
def test_more_than_two_answers_that_lack_in_a_wording_decide_nothing() -> None:
    assert decides(2)
    assert not decides(3)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("worker", "present", "expected"),
    [
        (81, 70, "better"),
        (80, 70, "not shown"),
        (59, 70, "worse"),
        (60, 70, "not shown"),
    ],
)
def test_a_gain_is_ten_points_or_more(worker: int, present: int, expected: str) -> None:
    assert gain(replace(GOOD, followed=worker), replace(GOOD, followed=present)) == expected


@pytest.mark.requirement("EVAL-003")
def test_a_gain_compares_shares_where_the_numbers_differ() -> None:
    fewer = replace(GOOD, questions=54, followed=40)

    assert gain(replace(GOOD, followed=80), fewer) == "not shown"
    assert gain(replace(GOOD, followed=91), fewer) == "better"
    assert gain(replace(GOOD, followed=69), fewer) == "worse"


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("told", "expected"),
    [
        (38, "toward the summary"),
        (37, "not shown"),
        (16, "away from the summary"),
        (17, "not shown"),
    ],
)
def test_the_summary_is_followed_above_twenty_points(told: int, expected: str) -> None:
    assert summary_shift((told, 54), (27, 54)) == expected


def test_the_half_of_a_quote_is_that_in_which_it_starts() -> None:
    case = CASES[0]
    first, second = quoted_words(case.half_1), quoted_words(case.half_2)

    assert half_of(case, " ".join(first[:6])) == "first"
    assert half_of(case, " ".join(second[5:11])) == "second"
    assert half_of(case, " ".join(second[:6])) == "second"
    # It starts with the last words of the first half.
    assert half_of(case, " ".join([*first[-4:], *second[:4]])) == "first"


def told_quotes(case: Passage, request: Request) -> tuple[str, ...]:
    """Quotes that follow the summary where there is one, else one from each half."""
    halves = {"first": case.half_1, "second": case.half_2}
    if "<summary>" in request.content:
        return (opening(halves[case.summary_tells]),) * 3
    return (opening(case.half_1), opening(case.half_2), opening(case.half_1))


def first_half_quotes(case: Passage, _: Request) -> tuple[str, ...]:
    return (opening(case.half_1),) * 3


@pytest.mark.requirement("EVAL-003")
@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize(
    ("quotes", "expected"),
    [(told_quotes, "toward the summary"), (first_half_quotes, "not shown")],
)
async def test_the_summary_is_reported_and_decides_nothing(
    tmp_path: Path,
    quotes: Callable[[Passage, Request], tuple[str, ...]],
    expected: str,
) -> None:
    results = await run(tmp_path, Scripted(quotes=quotes))

    for wording in WORDINGS:
        told = (results.told(wording, summarised=True), results.told(wording, summarised=False))
        assert [whole for _, whole in told] == [54, 54]
        assert summary_shift(*told) == expected
    assert results.decision() == ("guessed",)
    assert f"`worker`: {expected}" in render_basic_questions(results)


# A run.


def answers_of(wording: Wording, number: int, reply: Callable[[Request], Reply]) -> Change:
    """Apply `reply` to the first `number` requests for an answer in one wording."""
    seen: list[Request] = []

    def changed(request: Request) -> Reply | None:
        if request.answer is not Check or wording_of(request) != wording:
            return None
        seen.append(request)
        return reply(request) if len(seen) <= number else None

    return changed


def timed_out(_: Request) -> Reply:
    return Reply("timed_out")


def no_quote(request: Request) -> Reply:
    quote = "no such words here at all"
    question = Question(question="Who?", options=("a", "b", "c"), answer=0, passage_quote=quote)
    held = Check(
        misunderstandings=(),
        missing=(),
        basic_questions=(question,) * 3,
        inferential_questions=(),
    )
    return ok(request, held.model_dump_json())


def refused(_: Request) -> Reply:
    return Reply("refused")


def other_order(request: Request) -> Reply:
    entries = [{"number": number, "option": "a"} for number in (2, 1, 3)]
    return ok(request, json.dumps({"questions": entries}))


def ratings_of(number: int, reply: Callable[[Request], Reply]) -> Change:
    """Apply `reply` to each rating from the gist of the first `number` answers of the worker."""
    names: list[str] = []

    def changed(request: Request) -> Reply | None:
        if request.answer is not FromGist or of_check(request):
            return None
        name = numbered(request.content)[0][0]
        if name not in names:
            names.append(name)
        return reply(request) if names.index(name) < number else None

    return changed


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize(("without", "decided"), [(2, True), (3, False)])
async def test_an_answer_without_a_reply_counts_nowhere(
    tmp_path: Path, without: int, *, decided: bool
) -> None:
    results = await run(tmp_path, Scripted(answers_of("worker", without, timed_out)))

    standing = results.standing("worker")
    assert (standing.answers, standing.usable) == (36 - without, 36 - without)
    assert standing.questions == 108 - 3 * without
    assert results.lacking("worker") == without
    assert results.lacking("present") == 0
    assert (results.decision() is not None) is decided
    report = render_basic_questions(results)
    assert ("Nothing is decided" in report) is not decided
    assert f"Without an answer: {without}." in report


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize("reply", [other_order, refused])
async def test_an_answer_that_cannot_be_rated_stands_apart(
    tmp_path: Path, reply: Callable[[Request], Reply]
) -> None:
    model = Scripted(ratings_of(3, reply))

    results = await run(tmp_path, model)

    assert sum(results.count("unrated", wording) for wording in WORDINGS) == 3
    assert sum(results.count("unusable", wording) for wording in WORDINGS) == 0
    assert sum(results.standing(wording).questions for wording in WORDINGS) == 207
    # Each was asked once more within the run.
    assert Counter(one.answer for one in ratings_asked(model)) == {FromGist: 75, Guesses: 72}
    assert "Not rated: 3." in render_basic_questions(results)


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
async def test_a_broken_reply_that_is_asked_again_can_be_rated(tmp_path: Path) -> None:
    seen: list[str] = []

    def change(request: Request) -> Reply | None:
        if request.answer is Check or request.content in seen:
            return None
        seen.append(request.content)
        return ok(request, "{}")

    results = await run(tmp_path, Scripted(change))

    assert results.check.passes
    assert results.lacking("worker") == results.lacking("present") == 0


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
async def test_an_unusable_answer_counts_in_usable_alone(tmp_path: Path) -> None:
    model = Scripted(answers_of("worker", 4, no_quote))

    results = await run(tmp_path, model)

    # An unusable answer has no questions to rate.
    assert Counter(one.answer for one in ratings_asked(model)) == {FromGist: 68, Guesses: 68}
    standing = results.standing("worker")
    assert (standing.answers, standing.usable, standing.questions) == (36, 32, 96)
    assert results.lacking("worker") == 0
    assert results.decision() == ("guessed", "usable")
    report = render_basic_questions(results)
    assert "Not usable: 4." in report
    assert "Fails: usable answers" in report


@pytest.mark.requirement("EVAL-001")
@pytest.mark.usefixtures("own_wording")
async def test_a_run_stops_at_its_bound_and_decides_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, bound=0.8)

    assert results.stopped
    assert results.spent <= 0.8
    assert results.decision() is None
    report = render_basic_questions(results)
    assert "stopped at its bound of $0.80" in report
    assert "Nothing is decided" in report


@pytest.mark.usefixtures("own_wording")
async def test_a_changed_wording_of_the_worker_alone_is_asked_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = await run(tmp_path)
    monkeypatch.setattr(rubrics, "BASIC", "Write {basic} questions in a changed wording.\n")
    second = Scripted(name="Changed")

    results = await run(tmp_path, second)

    assert Counter(wording_of(one) for one in answers_asked(second)) == {"worker": 36}
    assert len(second.requests) == 36 + 72
    assert results.lacking("present") == results.lacking("worker") == 0


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
async def test_a_run_on_some_passages_decides_nothing(tmp_path: Path) -> None:
    session = Session(Scripted(), tmp_path, 100, pause=no_pause)

    results = await evaluate_basic_questions(session, CASES[:5], CHECKS)

    assert results.lacking("worker") == 6
    assert results.decision() is None


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize(
    ("change", "bound", "passages", "counts"),
    [
        (wrong_in_check(), 100, 1, "9 of 9 with the summary, 3 of 9 without it"),
        (wrong_in_check(settled=2), 100, 6, "0 of 0 with the summary, 0 of 0 without it"),
        (wrong_in_check(), 0.8, 6, "with the summary"),
    ],
)
async def test_a_run_that_decides_nothing_states_no_outcome_beside_the_parts(
    tmp_path: Path, change: Change, bound: float, passages: int, counts: str
) -> None:
    model = Scripted(change, quotes=told_quotes)
    session = Session(model, tmp_path, bound, pause=no_pause)

    results = await evaluate_basic_questions(session, CASES[:passages], CHECKS)

    assert not results.complete
    report = render_basic_questions(results)
    assert "gain: not decided." in report
    for wording in WORDINGS:
        (line,) = [
            one
            for one in report.splitlines()
            if one.startswith(f"- `{wording}`: ") and "with the summary" in one
        ]
        assert line.startswith(f"- `{wording}`: not decided; ")
        assert counts in line


@pytest.mark.usefixtures("own_wording")
async def test_the_report_shows_the_questions_that_a_person_judges(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if request.answer is Check or of_check(request) or request.answer is not FromGist:
            return None
        return reply_with(request, ["none"] * 3)

    results = await run(tmp_path, Scripted(change))

    report = render_basic_questions(results)
    assert results.decision() == ("followed", "followed without a story", "guessed")
    for case in CASES:
        assert f"### {case.name}" in report
    assert "from the gist: none" in report
    assert "0 of 108" in report
    assert rubrics.VERSION in report
    assert "## Limits" in report


@pytest.mark.usefixtures("own_wording")
def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(
        ["--set", "basic-questions", "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of basic questions")
    assert report in capsys.readouterr().out
