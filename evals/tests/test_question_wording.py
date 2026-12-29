"""The evaluation of the rewording of questions: its cases, its requests, its rule and a run."""

import json
import math
import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from dogear_worker import rewording_instructions as rewording
from dogear_worker.check_format import Check
from evals.__main__ import Places, main
from evals.basic_questions import PASSAGES
from evals.cases import TEXTS
from evals.models import HAIKU, JUDGE, SONNET, Reply, Request
from evals.question_wording import (
    CANDIDATES,
    PAIRS_FILE,
    REPETITIONS,
    Candidate,
    Case,
    WordingResults,
    evaluate_question_wording,
    load_cases,
    load_pairs,
)
from evals.question_wording_decision import (
    Direction,
    Part,
    Standing,
    Wording,
    choose,
    decides,
    failed_parts,
    judge_passes,
)
from evals.question_wording_instructions import (
    BATCH,
    PAIR_BATCH,
    Comparisons,
    Judgements,
)
from evals.question_wording_report import render_question_wording
from evals.session import Session
from evals.story_cases import STORIES

CASES = load_cases(PASSAGES, STORIES, TEXTS)
PAIRS = load_pairs(PAIRS_FILE)
NATURAL_BY_TEXT = {pair.question: pair.natural for pair in PAIRS.wording}
SAME_BY_TEXTS = {(pair.before.question, pair.after.question): pair.same for pair in PAIRS.meaning}
REASON = "Because of this."
HAIKU_MEDIUM, SONNET_LOW, SONNET_MEDIUM = CANDIDATES
# What a rewording of each candidate adds to a question, which names no candidate.
MARKS = {(HAIKU, "medium"): "(alpha)", (SONNET, "low"): "(beta)", (SONNET, "medium"): "(gamma)"}


def opening(case: Case) -> str:
    return " ".join(case.passage.split()[:8])


def numbered(content: str) -> list[tuple[int, str, list[str]]]:
    """The questions of a material or of a request to the judge of the wording."""
    found = re.finditer(r"^(\d+)\. (.*)\n((?:   - .*\n?)+)", content, re.MULTILINE)
    return [
        (int(one[1]), str(one[2]), [str(option[1]) for option in re.finditer(r"   - (.*)", one[3])])
        for one in found
    ]


def paired(content: str) -> list[tuple[int, str, str]]:
    """The number, the question before and the question after of each pair."""
    found = re.finditer(
        r"^(\d+)\.\nbefore: (.*)\n(?:   - .*\n)+after: (.*)$", content, re.MULTILINE
    )
    return [(int(one[1]), str(one[2]), str(one[3])) for one in found]


def ok(request: Request, text: str) -> Reply:
    return Reply("ok", text, request.model, "end_turn", 1000, 500)


type Change = Callable[[Request], Reply | None]
type Reword = Callable[[Request, int, str], str | None]


def marked(request: Request, _number: int, question: str) -> str:
    return f"{question} {MARKS[request.model, request.effort]}"


def unchanged(_request: Request, _number: int, question: str) -> str:
    return question


@dataclass
class Scripted:
    """Writes questions that tell their case to the model alone, and rewords with a mark."""

    natural: Callable[[str], bool] = lambda _: True
    same: Callable[[str, str], bool] = lambda _before, _after: True
    reword: Reword = marked
    change: Change = lambda _: None
    seconds: Callable[[Request], float] = lambda _: 1.0
    # Whether the judge answers a pair of its check against the key.
    flip: Callable[[str], bool] = lambda _: False
    requests: list[Request] = field(default_factory=list)
    now: float = 0.0
    asked_of: Counter[int] = field(default_factory=Counter)

    def clock(self) -> float:
        return self.now

    def written(self, request: Request) -> Reply:
        (index,) = [at for at, case in enumerate(CASES) if opening(case) in request.content]
        self.asked_of[index] += 1
        time = self.asked_of[index]

        def question(part: int) -> dict[str, object]:
            return {
                "question": f"What happens in part {part} of text {index} at time {time}?",
                "options": [f"Option {letter} of {part}/{index}/{time}" for letter in "abc"],
                "answer": part % 3,
                "passage_quote": opening(CASES[index]),
            }

        check = {
            "misunderstandings": [],
            "missing": [],
            "basic_questions": [question(part) for part in (1, 2, 3)],
            "inferential_questions": [question(part) for part in (4, 5)],
        }
        return ok(request, json.dumps(check))

    def reworded(self, request: Request) -> Reply:
        items = [
            {"number": number, "question": text, "options": options}
            for number, question, options in numbered(request.content)
            if (text := self.reword(request, number, question)) is not None
        ]
        return ok(request, json.dumps({"items": items}))

    def judged(self, request: Request) -> Reply:
        judgements: list[dict[str, object]] = []
        for number, question, _ in numbered(request.content):
            key = NATURAL_BY_TEXT.get(question)
            natural = self.natural(question) if key is None else key is not self.flip(question)
            judgements.append(
                {
                    "number": number,
                    "natural": natural,
                    "fault": "" if natural else "translated",
                    "reason": "" if natural else REASON,
                }
            )
        return ok(request, json.dumps({"judgements": judgements}))

    def compared(self, request: Request) -> Reply:
        comparisons: list[dict[str, object]] = []
        for number, before, after in paired(request.content):
            key = SAME_BY_TEXTS.get((before, after))
            same = self.same(before, after) if key is None else key is not self.flip(before)
            comparisons.append(
                {
                    "number": number,
                    "same": same,
                    "fault": "" if same else "question",
                    "reason": "" if same else REASON,
                }
            )
        return ok(request, json.dumps({"comparisons": comparisons}))

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        self.now += self.seconds(request)
        if (changed := self.change(request)) is not None:
            return changed
        answers: Mapping[type, Callable[[Request], Reply]] = {
            Check: self.written,
            rewording.Reworded: self.reworded,
            Judgements: self.judged,
            Comparisons: self.compared,
        }
        return answers[request.answer](request)


async def no_pause(_: float) -> None:
    return


async def run(
    tmp_path: Path, model: Scripted, bound: float = 1000.0, cases: tuple[Case, ...] = CASES
) -> WordingResults:
    session = Session(model, tmp_path, bound, clock=model.clock, pause=no_pause)
    return await evaluate_question_wording(session, cases, PAIRS)


def first_part_is_not_natural(text: str) -> bool:
    """A judge that finds one question in five of `present` not natural, and no reworded one."""
    return "part 1 " not in text or text.endswith(")")


def test_the_cases_are_fourteen_dutch_and_twelve_english_ones() -> None:
    assert Counter(case.language for case in CASES) == {"nl": 14, "en": 12}
    assert len({case.name for case in CASES}) == len(CASES)
    assert {case.name.split("/")[0] for case in CASES} == {
        "en-argues",
        "en-informs",
        "en-middle",
        "en-orchard",
        "en-tells",
        "nl-argues",
        "nl-easy",
        "nl-harbour",
        "nl-hard",
        "nl-informs",
        "nl-tells",
    }


def test_each_case_is_asked_in_the_other_language_without_a_summary() -> None:
    for case in CASES:
        request = case.request()
        assert {request.language, request.own_language} == {"nl", "en"}
        assert (request.basic_questions, request.inferential_questions) == (3, 2)
        assert (request.summary, request.words, request.earlier) == (None, [], [])


def test_the_candidates_are_those_of_the_plan() -> None:
    assert [(one.name, one.model, one.effort) for one in CANDIDATES] == [
        ("haiku, medium", HAIKU, "medium"),
        ("sonnet, low", SONNET, "low"),
        ("sonnet, medium", SONNET, "medium"),
    ]


def test_a_name_that_no_case_has_is_refused() -> None:
    with pytest.raises(ValueError, match="no such text"):
        _ = load_cases(PASSAGES, STORIES, TEXTS, ("nobody",))


def test_the_judges_are_checked_on_ten_pairs_each() -> None:
    wording = Counter((pair.own, pair.natural) for pair in PAIRS.wording)
    assert wording == {("en", True): 5, ("en", False): 5, ("nl", True): 5, ("nl", False): 5}
    assert all(pair.book != pair.own for pair in PAIRS.wording)
    assert Counter(pair.same for pair in PAIRS.meaning) == {True: 5, False: 5}
    assert {pair.own for pair in PAIRS.meaning} == {"nl", "en"}


def wording(nl: tuple[int, int] = (0, 100), en: tuple[int, int] = (0, 100)) -> Wording:
    return Wording(questions={"nl": nl[1], "en": en[1]}, unnatural={"nl": nl[0], "en": en[0]})


PRESENT = wording((12, 100), (12, 100))


def standing(name: str = "one", **changed: object) -> Standing:
    held = Standing(
        name=name, wording=wording(), changed=0, asked=100, usable=100, median_ms=5000, cost=1.0
    )
    return replace(held, **changed)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("held", "present", "failed"),
    [
        (standing(), PRESENT, ()),
        (standing(wording=wording((6, 100), (6, 100))), PRESENT, ()),
        (standing(wording=wording((7, 100), (0, 100))), PRESENT, ("natural",)),
        (standing(wording=wording((0, 100), (7, 100))), PRESENT, ("natural",)),
        (standing(wording=wording((3, 50), (0, 100))), PRESENT, ()),
        (standing(wording=wording((4, 50), (0, 100))), PRESENT, ("natural",)),
        (standing(wording=wording((5, 100), (5, 100))), wording((10, 100), (10, 100)), ()),
        (standing(wording=wording((5, 100), (5, 100))), wording((10, 100), (9, 100)), ("gain",)),
        (standing(wording=wording((3, 100), (3, 100))), wording((6, 50), (6, 150)), ()),
        (standing(wording=wording((3, 50), (3, 50))), wording((6, 100), (6, 100)), ("gain",)),
        (standing(wording=wording((1, 100), (0, 100))), wording(), ("gain",)),
        (standing(), wording(), ()),
        (standing(changed=4), PRESENT, ()),
        (standing(changed=5), PRESENT, ("meaning",)),
        (standing(asked=100, usable=95), PRESENT, ()),
        (standing(asked=100, usable=94), PRESENT, ("usable",)),
        (standing(asked=20, usable=19), PRESENT, ()),
        (standing(median_ms=10_000), PRESENT, ()),
        (standing(median_ms=10_001), PRESENT, ("wait",)),
        (standing(median_ms=None), PRESENT, ("wait",)),
    ],
)
def test_each_part_of_the_rule_at_its_limit_and_one_beyond_it(
    held: Standing, present: Wording, failed: tuple[Part, ...]
) -> None:
    assert failed_parts(held, present) == failed


@pytest.mark.requirement("EVAL-003")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    nothing = standing(wording=wording((0, 0), (0, 0)), asked=0, usable=0, median_ms=None)

    assert failed_parts(nothing, PRESENT) == ("natural", "gain", "meaning", "usable", "wait")
    one_direction = standing(wording=wording((0, 100), (0, 0)))
    assert failed_parts(one_direction, PRESENT) == ("natural",)
    assert failed_parts(standing(), wording((0, 0), (0, 0))) == ("gain",)


def few(unnatural: int) -> Wording:
    return wording((unnatural, 100), (0, 100))


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("first", "second", "winner"),
    [
        (standing("a", wording=few(5)), standing("b", wording=few(2)), "b"),
        (standing("a", wording=few(2)), standing("b", wording=few(5)), "a"),
        (standing("a", wording=few(4), cost=1.0), standing("b", wording=few(2), cost=2.0), "a"),
        (standing("a", wording=few(4), cost=2.0), standing("b", wording=few(2), cost=1.0), "b"),
        (standing("a", wording=few(3), cost=1.0), standing("b", wording=few(2), cost=1.0), "a"),
        (standing("a", changed=5), standing("b", wording=few(6)), "b"),
    ],
    ids=[
        "the fewest not natural",
        "the fewest, in the other order",
        "a tie goes to the lower cost",
        "the lower cost, in the other order",
        "then to the order of the candidates",
        "only one that holds",
    ],
)
def test_each_step_of_the_choice(first: Standing, second: Standing, winner: str) -> None:
    chosen = choose([first, second], PRESENT, complete=True)

    assert chosen is not None
    assert chosen.name == winner


@pytest.mark.requirement("EVAL-003")
def test_nothing_is_chosen_where_none_holds_or_the_run_is_incomplete() -> None:
    assert choose([standing(changed=5)], PRESENT, complete=True) is None
    assert choose([standing()], PRESENT, complete=False) is None


def test_the_limits_of_a_run_that_decides() -> None:
    assert (decides(3), decides(4)) == (True, False)
    assert (judge_passes(9, 10), judge_passes(8, 10), judge_passes(0, 0)) == (True, False, False)


def labels(model_results: WordingResults) -> Counter[str]:
    return Counter(step for step, _ in model_results.rows)


async def test_a_run_asks_questions_rewordings_and_judgements_in_that_order(
    tmp_path: Path,
) -> None:
    results = await run(tmp_path, Scripted())

    asked = labels(results)
    answers = REPETITIONS * len(CASES)
    assert answers == 52
    assert asked["check judges"] == 4
    assert asked["questions"] == answers
    for candidate in CANDIDATES:
        assert asked[f"rewordings {candidate.name}"] == answers
    # Each text once: those of `present` and of three candidates, by the language of the book.
    dutch, english = 14 * REPETITIONS * 5, 12 * REPETITIONS * 5
    assert asked["judge wording"] == math.ceil(4 * dutch / BATCH) + math.ceil(4 * english / BATCH)
    assert asked["judge meaning"] == math.ceil(3 * dutch / PAIR_BATCH) + math.ceil(
        3 * english / PAIR_BATCH
    )
    steps = list(dict.fromkeys(step.split(" ")[0] for step, _ in results.rows))
    assert steps == ["check", "questions", "rewordings", "judge"]
    order = [step for step, _ in results.rows if step.startswith("judge")]
    assert order == sorted(order, reverse=True)


async def test_a_judge_sees_neither_the_variant_nor_the_case_nor_the_passage(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    judged = [request for request in model.requests if request.model == JUDGE]
    assert judged
    hidden = ["present", "haiku", "sonnet", "medium", *(one.model for one in CANDIDATES)]
    hidden += [case.name for case in CASES] + [opening(case) for case in CASES]
    for request in judged:
        shown = request.instructions + request.content
        assert not [word for word in hidden if word in shown]
        assert request.effort == "low"


async def test_a_text_is_judged_once_however_many_answers_hold_it(tmp_path: Path) -> None:
    model = Scripted(reword=unchanged)

    results = await run(tmp_path, model)

    judged = [
        question
        for request in model.requests
        if request.answer is Judgements
        for _, question, _ in numbered(request.content)
        if question not in NATURAL_BY_TEXT
    ]
    assert len(judged) == len(set(judged)) == 52 * 5
    # A question that stayed as it was is the same without a judge.
    assert labels(results)["judge meaning"] == 0
    for candidate in CANDIDATES:
        held = results.standing(candidate)
        assert (held.changed, held.wording.all_questions) == (0, 52 * 5)
        assert results.lacking(candidate) == 0


@pytest.mark.requirement("EVAL-003")
async def test_a_run_chooses_by_the_rule_alone(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural))

    assert results.complete
    present = results.present()
    assert (present.all_unnatural, present.all_questions) == (52, 260)
    assert (present.unnatural, present.questions) == ({"nl": 28, "en": 24}, {"nl": 140, "en": 120})
    for candidate in CANDIDATES:
        held = results.standing(candidate)
        assert results.failed(candidate) == ()
        assert (held.wording.all_unnatural, held.asked, held.usable) == (0, 52, 52)
        assert held.median_ms == 1000
    # All hold and tie, so the lowest cost decides.
    assert results.decision() == HAIKU_MEDIUM


@pytest.mark.requirement("EVAL-003")
async def test_a_candidate_whose_questions_stay_not_natural_is_not_chosen(tmp_path: Path) -> None:
    def natural(text: str) -> bool:
        return first_part_is_not_natural(text) and "(alpha)" not in text

    results = await run(tmp_path, Scripted(natural=natural))

    assert results.failed(HAIKU_MEDIUM) == ("natural", "gain")
    assert results.decision() == SONNET_LOW


@pytest.mark.requirement("EVAL-003")
async def test_a_candidate_that_changes_what_is_asked_is_not_chosen(tmp_path: Path) -> None:
    def same(_before: str, after: str) -> bool:
        return not ("(beta)" in after and "part 2 " in after)

    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural, same=same))

    assert results.standing(SONNET_LOW).changed == 52
    assert results.failed(SONNET_LOW) == ("meaning",)
    assert results.failed(SONNET_MEDIUM) == ()
    assert results.decision() == HAIKU_MEDIUM


async def test_a_rewording_that_leaves_a_question_out_counts_against_its_candidate(
    tmp_path: Path,
) -> None:
    def reword(request: Request, number: int, question: str) -> str | None:
        if request.model == HAIKU and number == 2:
            return None
        return marked(request, number, question)

    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural, reword=reword))

    held = results.standing(HAIKU_MEDIUM)
    assert (held.asked, held.usable) == (52, 0)
    assert results.failed(HAIKU_MEDIUM) == ("usable", "wait")
    # The worker keeps the question that is left out, and takes the others.
    kept = [one.questions[1].question for one in results.of(HAIKU_MEDIUM)]
    assert all(text.endswith("?") for text in kept)
    assert all(one.questions[0].question.endswith("(alpha)") for one in results.of(HAIKU_MEDIUM))
    assert held.wording.all_questions == 260
    assert results.decision() == SONNET_LOW


async def test_a_rewording_slower_than_the_worker_waits_is_not_usable(tmp_path: Path) -> None:
    def seconds(request: Request) -> float:
        return 20.5 if request.model == HAIKU else 1.0

    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural, seconds=seconds))

    held = results.standing(HAIKU_MEDIUM)
    assert (held.asked, held.usable, held.median_ms) == (52, 0, None)
    # The worker would answer with the first questions, which are those of `present`.
    assert held.wording.all_unnatural == results.present().all_unnatural == 52
    assert results.decision() == SONNET_LOW


def wrong_on(own: Direction, count: int) -> Callable[[str], bool]:
    """A judge that answers this many pairs of one language against their key."""
    texts = [pair.question for pair in PAIRS.wording if pair.own == own][:count]
    return lambda question: question in texts


@pytest.mark.parametrize("own", ["nl", "en"])
async def test_a_judge_right_on_nine_of_ten_goes_on(tmp_path: Path, own: Direction) -> None:
    results = await run(tmp_path, Scripted(flip=wrong_on(own, 1)))

    assert results.check.wording[own] == (9, 10)
    assert results.check.passes
    assert results.written


@pytest.mark.parametrize("own", ["nl", "en"])
async def test_a_judge_right_on_eight_of_ten_stops_the_run(tmp_path: Path, own: Direction) -> None:
    model = Scripted(natural=first_part_is_not_natural, flip=wrong_on(own, 2))

    results = await run(tmp_path, model)

    assert results.check.wording[own] == (8, 10)
    assert not results.check.passes
    assert results.decision() is None
    assert {request.model for request in model.requests} == {JUDGE}
    assert "A judge did not pass its check." in render_question_wording(results)


async def test_a_judge_of_the_meaning_that_fails_its_check_stops_the_run(tmp_path: Path) -> None:
    befores = [pair.before.question for pair in PAIRS.meaning][:2]

    results = await run(tmp_path, Scripted(flip=lambda question: question in befores))

    assert results.check.meaning == (8, 10)
    assert results.decision() is None
    assert not results.written


def without_reply(count: int, answer: type) -> Change:
    """The service fails this many requests for one kind of answer, however often they are sent."""
    failed: list[str] = []

    def change(request: Request) -> Reply | None:
        if request.answer is not answer or (request.model == SONNET and request.effort == "low"):
            return None
        if request.content not in failed and len(failed) < count:
            failed.append(request.content)
        if request.content in failed:
            return Reply("service_error", "", "", "", 0, 0)
        return None

    return change


@pytest.mark.requirement("EVAL-002")
async def test_an_answer_without_a_reply_stands_apart(tmp_path: Path) -> None:
    model = Scripted(natural=first_part_is_not_natural, change=without_reply(3, Check))

    results = await run(tmp_path, model)

    assert Counter(one.state for one in results.written)["unanswered"] >= 3
    lacking = results.lacking()
    assert 3 <= lacking <= 6
    assert results.present().all_questions == (52 - lacking) * 5
    assert {row.status for row in results.failures} == {"service_error"}
    assert "service_error" in render_question_wording(results)


@pytest.mark.requirement("EVAL-002")
async def test_a_rewording_without_a_reply_counts_in_no_part(tmp_path: Path) -> None:
    change = without_reply(2, rewording.Reworded)
    model = Scripted(natural=first_part_is_not_natural, change=change)

    results = await run(tmp_path, model)

    held = results.standing(HAIKU_MEDIUM)
    assert (held.asked, held.usable) == (50, 50)
    assert results.lacking(HAIKU_MEDIUM) == 2
    assert results.failed(HAIKU_MEDIUM) == ()
    assert results.complete


@pytest.mark.requirement("EVAL-003")
async def test_more_than_three_answers_without_a_reply_decide_nothing(tmp_path: Path) -> None:
    change = without_reply(4, rewording.Reworded)
    model = Scripted(natural=first_part_is_not_natural, change=change)

    results = await run(tmp_path, model)

    assert results.lacking(HAIKU_MEDIUM) == 4
    assert results.decision() is None
    report = render_question_wording(results)
    assert "Nothing is decided." in report
    assert "`haiku, medium`: 4 of its 52 answers lack a reply or a judgement" in report


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_stops_at_its_bound_reports_what_it_has_and_chooses_nothing(
    tmp_path: Path,
) -> None:
    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural), bound=3.0)

    assert results.stopped
    assert results.spent <= 3.0
    assert results.decision() is None
    report = render_question_wording(results)
    assert "stopped at its bound of $3.00" in report
    assert "Nothing is decided." in report


async def test_a_run_on_some_cases_decides_nothing(tmp_path: Path) -> None:
    some = load_cases(PASSAGES, STORIES, TEXTS, ("nl-tells", "en-tells"))

    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural), cases=some)

    assert len(results.written) == 8
    assert results.decision() is None


async def test_the_report_shows_what_a_person_judges(tmp_path: Path) -> None:
    def same(_before: str, after: str) -> bool:
        return not ("(gamma)" in after and "part 3 of text 0 at time 1" in after)

    results = await run(tmp_path, Scripted(natural=first_part_is_not_natural, same=same))

    report = render_question_wording(results)

    assert "**The choice: `haiku, medium`.**" in report
    assert "| Not natural, over both |" in report
    assert "52 of 260" in report
    assert "What happens in part 1 of text 0 at time 1? [Option a of 1/0/1 |" in report
    assert f"translated: {REASON}" in report
    assert "- `sonnet, medium`, " in report
    assert "after: What happens in part 3 of text 0 at time 1? (gamma)" in report
    assert f"question: {REASON}" in report
    assert "wait median 1 s" in report
    assert "## Limits" in report


@pytest.mark.parametrize("texts", ["", "nl-tells,en-orchard"])
def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], texts: str
) -> None:
    status = main(
        ["--set", "question-wording", "--run", "one", "--texts", texts],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(natural=first_part_is_not_natural),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of the rewording of questions")
    assert report in capsys.readouterr().out
    assert ("Nothing is decided" in report) is bool(texts)


def test_a_candidate_is_one_model_with_one_effort() -> None:
    assert len({(one.model, one.effort) for one in CANDIDATES}) == len(CANDIDATES)
    assert Candidate("a", HAIKU, "low") not in CANDIDATES
