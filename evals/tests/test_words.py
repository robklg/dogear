"""The evaluation of explanations: its cases, its requests, its rule and a run."""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from dogear_domain.reading import quoted_words, word_key
from dogear_worker import rubrics
from dogear_worker.assessment import assess
from dogear_worker.check_format import CheckWithWords, ExplainedWord, Question
from dogear_worker.ports import LlmProvider, ProviderUnavailable
from dogear_worker_contract.assessment import AssessmentRequest
from evals.__main__ import Places, main
from evals.models import JUDGE, Reply, Request
from evals.session import Session
from evals.word_decision import WordStanding, decides, failed_parts
from evals.word_instructions import JudgedWord, WordJudgement
from evals.word_report import render_words
from evals.word_variants import PRESENT_WORDS
from evals.words import (
    CASES_FILE,
    PAIRS_FILE,
    VARIANTS,
    Variant,
    WordCase,
    WordResults,
    asking,
    evaluate_words,
    load_cases,
    load_pairs,
)

CASES = load_cases(CASES_FILE)
PAIRS = load_pairs(PAIRS_FILE)
# A wording of the worker that is its own, so no test depends on the wording of today.
WORKER_WORDS = "Explain the words as the worker does, in {own}, for a child {ages}. "


@pytest.fixture
def own_wording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rubrics, "WORDS", WORKER_WORDS)


def tag(content: str, name: str) -> str:
    found = re.search(rf"<{name}>\n(.*?)\n</{name}>", content, re.DOTALL)
    assert found is not None
    return found[1]


def sentences(passage: str) -> list[str]:
    # A mark inside quotation marks ends no sentence where a small letter follows.
    return re.split(r"(?:(?<=[.!?])|(?<=[.!?]\"))\s+(?=\"?[A-Z])", passage)


def sentence_of(passage: str, word: str) -> str:
    (found,) = [one for one in sentences(passage) if f" {word_key(word)} " in f" {word_key(one)} "]
    return found


def explanation_of(case: WordCase, place: int) -> str:
    return f"What word {place} of {case.name} means here."


def written(request: Request) -> CheckWithWords:
    """A usable answer to the request of a case."""
    passage = tag(request.content, "passage")
    (case,) = [one for one in CASES if one.passage == passage]
    words = tuple(
        ExplainedWord(
            word=held.word,
            explanation=explanation_of(case, place),
            question=f"What does {held.word} mean?",
            options=("one", "two", "three"),
            answer=0,
            passage_quote=sentence_of(passage, held.word),
        )
        for place, held in enumerate(case.words)
    )
    basic = tuple(
        Question(
            question=f"Who did it {number}?",
            options=("yes", "no", "maybe"),
            answer=0,
            passage_quote=sentences(passage)[0],
        )
        for number in range(3)
    )
    return CheckWithWords(
        misunderstandings=(),
        missing=(),
        basic_questions=basic,
        inferential_questions=(),
        words=words,
    )


def asked(content: str) -> list[dict[str, str]]:
    """The fields of each word that the judge is asked about."""
    blocks = re.split(r"\n\n(?=\d+\.\n)", tag(content, "words"))
    return [
        dict(line.split(": ", 1) for line in block.split("\n") if ": " in line) for block in blocks
    ]


def judged(request: Request) -> WordJudgement:
    """Right on every pair of the check, and everything holds for the words of the cases."""
    known = {one.explanation: one for one in PAIRS}
    held: list[JudgedWord] = []
    for number, fields in enumerate(asked(request.content), start=1):
        pair = known.get(fields["explanation"])
        if pair:
            fits, names, adds = pair.fits, pair.names, pair.adds
        else:
            fits, names, adds = True, fields["depends on"] != "none", False
        held.append(JudgedWord(number=number, fits=fits, names=names, adds=adds))
    return WordJudgement(words=tuple(held))


def ok(request: Request, text: str) -> Reply:
    return Reply("ok", text, request.model, "end_turn", 1000, 500)


type Change = Callable[[Request], Reply | None]


class Scripted:
    def __init__(self, change: Change = lambda _: None) -> None:
        self.requests: list[Request] = []
        self.change: Change = change

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        changed = self.change(request)
        if changed:
            return changed
        answer = written(request) if request.answer is CheckWithWords else judged(request)
        return ok(request, answer.model_dump_json())


def of_check(request: Request) -> bool:
    return request.answer is WordJudgement and any(
        one.explanation in request.content for one in PAIRS
    )


def variant_of(request: Request) -> Variant | None:
    for variant in VARIANTS:
        if any(asking(case, variant).instructions == request.instructions for case in CASES):
            return variant
    return None


async def run(tmp_path: Path, change: Change = lambda _: None, bound: float = 100) -> WordResults:
    return await evaluate_words(Session(Scripted(change), tmp_path, bound), CASES, PAIRS)


async def no_pause(_: float) -> None:
    return None


# The cases.


def test_there_are_six_passages_in_two_languages_for_the_three_tiers() -> None:
    assert len(CASES) == 6
    assert Counter(case.language for case in CASES) == {"nl": 3, "en": 3}
    assert Counter(case.tier for case in CASES) == {"starter": 2, "explorer": 2, "navigator": 2}
    assert [case.language for case in CASES if case.own_language != case.language] == ["en"]
    assert {case.own_language for case in CASES} == {"nl", "en"}
    for case in CASES:
        assert 120 <= len(case.passage.split()) <= 180
        assert len(case.words) == 3
        assert sum(bool(held.depends_on) for held in case.words) == 1


def test_each_word_stands_once_in_its_passage_beside_what_it_depends_on() -> None:
    for case in CASES:
        for held in case.words:
            assert f" {word_key(case.passage)} ".count(f" {word_key(held.word)} ") == 1
            sentence = f" {word_key(sentence_of(case.passage, held.word))} "
            assert all(f" {word_key(other)} " in sentence for other in held.depends_on)
            assert held.here.strip()


def test_the_check_of_the_judge_has_eight_explanations_with_both_answers() -> None:
    assert len(PAIRS) == 8
    assert len({one.explanation for one in PAIRS}) == 8
    for part in ("fits", "names", "adds"):
        assert {getattr(one, part) for one in PAIRS} == {True, False}
    assert all(one.depends_on for one in PAIRS if one.names)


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


async def test_the_variant_worker_asks_as_the_worker_does() -> None:
    for case in CASES:
        request = case.request()
        provider = Recorder()

        _ = await assess(provider, request)

        measured = asking(case, "worker")
        assert provider.asked == [(measured.instructions, measured.content)]
        assert (measured.model, measured.effort, measured.max_tokens, measured.answer) == (
            rubrics.DEFAULT_MODEL,
            rubrics.EFFORT,
            rubrics.MAX_TOKENS,
            CheckWithWords,
        )
        assert (request.basic_questions, request.inferential_questions) == (3, 0)
        assert request.summary is None
        assert request.words == [held.word for held in case.words]


@pytest.mark.usefixtures("own_wording")
def test_the_two_variants_differ_in_the_words_instructions_alone() -> None:
    for case in CASES:
        present, worker = asking(case, "present"), asking(case, "worker")
        request = case.request()
        ages = rubrics.ages_of(request.youngest, request.oldest)
        own = {"nl": "Dutch", "en": "English"}[case.own_language]

        added = WORKER_WORDS.format(own=own, ages=ages)
        before = PRESENT_WORDS.format(own=own, ages=ages)
        assert worker.instructions.count(added) == 1
        assert present.instructions == worker.instructions.replace(added, before)
        assert replace(present, instructions=worker.instructions) == worker


@pytest.mark.usefixtures("own_wording")
async def test_the_judge_gets_the_passage_the_word_and_the_key_and_no_variant(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await evaluate_words(Session(model, tmp_path, 100), CASES, PAIRS)

    judging = [one for one in model.requests if one.model == JUDGE]
    of_cases = [one for one in judging if not of_check(one)]
    assert len(judging) - len(of_cases) == len(PAIRS)
    assert of_cases
    for request in judging:
        said = f"{request.instructions}\n{request.content}".casefold()
        assert not {"present", "worker", "variant"} & set(quoted_words(said))
        assert re.findall(r"<(\w+)>", request.content) == ["passage", "words"]
    for request in of_cases:
        (case,) = [one for one in CASES if one.passage == tag(request.content, "passage")]
        assert [
            (fields["word"], fields["key"], fields["depends on"])
            for fields in asked(request.content)
        ] == [(held.word, held.here, ", ".join(held.depends_on) or "none") for held in case.words]


@pytest.mark.usefixtures("own_wording")
async def test_each_variant_is_asked_three_times_of_each_passage(tmp_path: Path) -> None:
    model = Scripted()

    results = await evaluate_words(Session(model, tmp_path, 100), CASES, PAIRS)

    assert Counter(variant_of(one) for one in model.requests if one.model != JUDGE) == {
        "present": 18,
        "worker": 18,
    }
    for variant in VARIANTS:
        assert results.standing(variant) == WordStanding(18, 18, 36, 36, 0, 54, 54)
    assert results.lacking() == 0
    assert results.decision() == ()


# The judge.


def judge_wrong(part: str, numbers: int) -> Change:
    """A judge that says the opposite of one part on some pairs of its check."""
    wrong = [one.explanation for one in PAIRS][:numbers]

    def changed(request: Request) -> Reply | None:
        if not of_check(request) or not any(text in request.content for text in wrong):
            return None
        held = judged(request).words[0].model_dump()
        held[part] = not held[part]
        return ok(request, json.dumps({"words": [held]}))

    return changed


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("part", "numbers", "passing"),
    [
        ("fits", 1, False),
        ("names", 1, True),
        ("names", 2, False),
        ("adds", 1, True),
        ("adds", 2, False),
    ],
)
async def test_a_judge_that_fails_its_check_decides_nothing(
    tmp_path: Path, part: str, numbers: int, *, passing: bool
) -> None:
    model = Scripted(judge_wrong(part, numbers))

    results = await evaluate_words(Session(model, tmp_path, 100), CASES, PAIRS)

    assert results.checked.passes is passing
    assert (results.decision() is not None) is passing
    if not passing:
        assert len(model.requests) == len(PAIRS)
        assert "The judge did not pass its check." in render_words(results)


# The rule.

GOOD = WordStanding(
    doing=18, doing_held=18, ordinary=36, ordinary_fits=36, ordinary_adds=0, entries=54, usable=54
)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("worker", "present", "expected"),
    [
        (GOOD, GOOD, ()),
        (replace(GOOD, doing_held=14), GOOD, ()),
        (replace(GOOD, doing_held=13), GOOD, ("doing",)),
        (replace(GOOD, ordinary_fits=33), replace(GOOD, ordinary_fits=33), ()),
        (replace(GOOD, ordinary_fits=32), replace(GOOD, ordinary_fits=32), ("ordinary",)),
        (replace(GOOD, ordinary_fits=34), GOOD, ()),
        (replace(GOOD, ordinary_fits=33), GOOD, ("against present",)),
        (replace(GOOD, ordinary_adds=2), GOOD, ()),
        (replace(GOOD, ordinary_adds=3), GOOD, ("adds",)),
        (replace(GOOD, usable=52), GOOD, ()),
        (replace(GOOD, usable=51), GOOD, ("usable",)),
    ],
)
def test_each_part_of_the_rule_has_its_limit(
    worker: WordStanding, present: WordStanding, expected: tuple[str, ...]
) -> None:
    assert failed_parts(worker, present) == expected


@pytest.mark.requirement("EVAL-002")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    none = WordStanding(0, 0, 0, 0, 0, 0, 0)

    assert failed_parts(none, none) == ("doing", "ordinary", "against present", "adds", "usable")


@pytest.mark.requirement("EVAL-002")
def test_more_than_two_answers_that_lack_decide_nothing() -> None:
    assert decides(2)
    assert not decides(3)


# A run.


def answers_of(variant: Variant, numbers: int, reply: Callable[[Request], Reply]) -> Change:
    """Apply `reply` to the first `numbers` requests of one variant."""
    seen: list[Request] = []

    def changed(request: Request) -> Reply | None:
        if request.answer is not CheckWithWords or variant_of(request) != variant:
            return None
        seen.append(request)
        return reply(request) if len(seen) <= numbers else None

    return changed


def timed_out(_: Request) -> Reply:
    return Reply("timed_out")


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize(("without", "decided"), [(2, True), (3, False)])
async def test_a_request_without_an_answer_counts_nowhere(
    tmp_path: Path, without: int, *, decided: bool
) -> None:
    results = await run(tmp_path, answers_of("worker", without, timed_out))

    standing = results.standing("worker")
    assert (standing.entries, standing.usable) == (54 - 3 * without, 54 - 3 * without)
    assert results.lacking() == without
    assert (results.decision() is not None) is decided
    report = render_words(results)
    assert ("Nothing is decided" in report) is not decided
    assert "timed_out" in report


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
async def test_an_answer_without_a_judgement_counts_nowhere(tmp_path: Path) -> None:
    passage = CASES[0].passage

    def change(request: Request) -> Reply | None:
        judging = request.answer is WordJudgement and not of_check(request)
        if judging and tag(request.content, "passage") == passage:
            return ok(request, WordJudgement(words=()).model_dump_json())
        return None

    results = await run(tmp_path, change)

    # Both variants were explained alike, so one missing judgement holds for six answers.
    assert results.lacking() == 6
    assert results.standing("worker").entries == 45
    assert results.decision() is None
    assert "Without a judgement: 6." in render_words(results)


def without_quote(request: Request) -> Reply:
    held = written(request)
    first = held.words[0].model_copy(update={"passage_quote": "no such words here at all"})
    words = (first, *held.words[1:])
    return ok(request, held.model_copy(update={"words": words}).model_dump_json())


def same_options(request: Request) -> Reply:
    held = written(request)
    first = held.words[0].model_copy(update={"options": ("one", "one", "two")})
    words = (first, *held.words[1:])
    return ok(request, held.model_copy(update={"words": words}).model_dump_json())


def quote_without_the_word(request: Request) -> Reply:
    held = written(request)
    other = held.words[1].passage_quote
    first = held.words[0].model_copy(update={"passage_quote": other})
    words = (first, *held.words[1:])
    return ok(request, held.model_copy(update={"words": words}).model_dump_json())


def word_left_out(request: Request) -> Reply:
    held = written(request)
    return ok(request, held.model_copy(update={"words": held.words[1:]}).model_dump_json())


@pytest.mark.usefixtures("own_wording")
@pytest.mark.parametrize(
    "reply", [without_quote, same_options, quote_without_the_word, word_left_out]
)
async def test_an_entry_that_the_core_server_would_not_store_is_not_usable(
    tmp_path: Path, reply: Callable[[Request], Reply]
) -> None:
    results = await run(tmp_path, answers_of("worker", 1, reply))

    standing = results.standing("worker")
    assert (standing.entries, standing.usable) == (54, 53)
    held = standing.doing_held + standing.ordinary_fits
    assert held == 53
    assert results.standing("present").usable == 54
    assert "not usable" in render_words(results)


@pytest.mark.requirement("EVAL-002")
@pytest.mark.usefixtures("own_wording")
async def test_an_answer_that_was_cut_has_no_usable_entry(tmp_path: Path) -> None:
    results = await run(tmp_path, answers_of("worker", 1, lambda _: Reply("cut")))

    standing = results.standing("worker")
    assert (standing.entries, standing.usable) == (54, 51)
    assert results.lacking() == 0
    assert results.decision() == ("usable",)
    assert "Fails: usable entries" in render_words(results)


@pytest.mark.requirement("EVAL-001")
@pytest.mark.usefixtures("own_wording")
async def test_a_run_stops_at_its_bound_and_continues_with_a_higher_one(tmp_path: Path) -> None:
    whole = Scripted()
    _ = await evaluate_words(Session(whole, tmp_path / "whole", 100), CASES, PAIRS)
    first = Scripted()

    stopped = await evaluate_words(Session(first, tmp_path / "run", 0.8), CASES, PAIRS)

    assert stopped.stopped
    assert stopped.spent <= 0.8
    assert stopped.decision() is None
    report = render_words(stopped)
    assert "stopped at its bound of $0.80" in report
    assert "Nothing is decided" in report
    assert first.requests

    second = Scripted()
    results = await evaluate_words(Session(second, tmp_path / "run", 100), CASES, PAIRS)

    assert len(first.requests) + len(second.requests) == len(whole.requests)
    assert results.decision() == ()


@pytest.mark.requirement("EVAL-003")
@pytest.mark.usefixtures("own_wording")
async def test_the_report_names_what_fails_and_shows_each_disputed_explanation(
    tmp_path: Path,
) -> None:
    def change(request: Request) -> Reply | None:
        if request.answer is CheckWithWords and variant_of(request) == "worker":
            held = written(request)
            words = tuple(
                one.model_copy(update={"explanation": f"Worker: {one.explanation}"})
                for one in held.words
            )
            return ok(request, held.model_copy(update={"words": words}).model_dump_json())
        if request.answer is not WordJudgement or of_check(request):
            return None
        held_words = [one.model_dump() for one in judged(request).words]
        for entry, fields in zip(held_words, asked(request.content), strict=True):
            if fields["explanation"].startswith("Worker: ") and fields["depends on"] != "none":
                entry["names"] = False
        return ok(request, json.dumps({"words": held_words}))

    results = await run(tmp_path, change)

    assert results.decision() == ("doing",)
    report = render_words(results)
    assert "Fails: words that do something in their sentence" in report
    assert len(results.disputes()) == 18
    assert report.count(f"Worker: {explanation_of(CASES[0], 0)}") <= 3
    assert CASES[0].words[0].here in report
    assert "0 of 18" in report
    assert "18 of 18" in report


async def test_a_run_where_present_passes_too_says_so(tmp_path: Path) -> None:
    report = render_words(await run(tmp_path))

    assert "`present` passes too, so the set does not show the difference." in report
    assert rubrics.VERSION in report


@pytest.mark.requirement("EVAL-002")
async def test_a_run_on_some_passages_decides_nothing(tmp_path: Path) -> None:
    session = Session(Scripted(), tmp_path, 100, pause=no_pause)

    results = await evaluate_words(session, CASES[:2], PAIRS)

    assert results.lacking() == 24
    assert results.decision() is None


def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(
        ["--set", "words", "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of explanations")
    assert report in capsys.readouterr().out
