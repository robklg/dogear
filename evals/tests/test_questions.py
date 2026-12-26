"""The set questions: its cases, its judge, its rule and a whole run on a scripted model."""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from dogear_derived.tiers import ages_of
from dogear_domain.reading import Words, quote_start, quoted_words
from dogear_worker.check_format import Check
from dogear_worker.check_format import Question as Written
from dogear_worker.rubrics import DEFAULT_MODEL, EFFORT, MAX_TOKENS
from dogear_worker_contract import story_notes as contract
from evals.__main__ import Places, main
from evals.cases import TEXTS, load_texts
from evals.models import JUDGE, Reply, Request
from evals.question_decision import QuestionStanding, failed_parts
from evals.question_instructions import Judged, Judgement
from evals.question_report import render_questions
from evals.questions import (
    JUDGE_PAIRS,
    NOTES_DIR,
    Case,
    Results,
    evaluate_questions,
    load_cases,
    load_pairs,
)
from evals.session import Session
from evals.story_cases import STORIES, load_stories

AGES = {tier: ages_of(tier) for tier in ("starter", "explorer", "navigator")}
CASES = load_cases(TEXTS, STORIES, NOTES_DIR)
PAIRS = load_pairs(JUDGE_PAIRS)
ASKED_OF_CHECK = {
    question.question: question for passage in PAIRS for question in passage.questions
}
GOOD = QuestionStanding(
    basic=60,
    judged_basic=60,
    inferential=40,
    judged_inferential=40,
    questions=100,
    one_right=100,
    answers=20,
    usable=20,
    lacking=0,
)


def tag(content: str, name: str) -> str:
    return content.partition(f"<{name}>\n")[2].partition(f"\n</{name}>")[0]


def written(content: str) -> Check:
    """Three basic and two inferential questions, quoted from the passage."""
    words = tag(content, "passage").split()

    def question(text: str, number: int) -> Written:
        quote = " ".join(words[number * 4 : number * 4 + 4])
        return Written(
            question=f"{text} {number}?",
            # Each request its own questions, so that each has its own judgement.
            options=("yes it is", f"second {len(content)}", "third"),
            answer=0,
            passage_quote=quote,
        )

    return Check(
        misunderstandings=(),
        missing=(),
        basic_questions=tuple(question("Who did it", number) for number in range(3)),
        inferential_questions=tuple(question("Why did they", number) for number in range(3, 5)),
    )


def asked(content: str) -> list[tuple[int, str, dict[str, str]]]:
    """The number, the text and the options by letter of each question to the judge."""
    blocks = re.split(r"\n\n(?=\d+\. )", tag(content, "questions"))
    found: list[tuple[int, str, dict[str, str]]] = []
    for block in blocks:
        head, *lines = block.split("\n")
        number, _, text = head.partition(". ")
        options = dict(line.split(") ", 1) for line in lines)
        found.append((int(number), text, options))
    return found


def judged(content: str) -> Judgement:
    """Right on every question of the check, and on those of `written`."""
    held: list[Judged] = []
    for number, text, options in asked(content):
        pair = ASKED_OF_CHECK.get(text)
        if pair:
            held.append(Judged(number=number, kind=pair.kind, right=pair.right))
            continue
        kind = "inferential" if text.startswith("Why") else "basic"
        right = next(letter for letter, option in options.items() if option == "yes it is")
        held.append(Judged.model_validate({"number": number, "kind": kind, "right": [right]}))
    return Judgement(questions=tuple(held))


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
        answer = written(request.content) if request.answer is Check else judged(request.content)
        return ok(request, answer.model_dump_json())


def of_check(request: Request) -> bool:
    return request.answer is Judgement and any(text in request.content for text in ASKED_OF_CHECK)


def first_cases(change: Change, numbers: int) -> Change:
    """Apply `change` to the request of each of the first `numbers` cases only."""
    contents = [case.content() for case in CASES[:numbers]]

    def changed(request: Request) -> Reply | None:
        return change(request) if request.content in contents else None

    return changed


async def run(tmp_path: Path, change: Change = lambda _: None, bound: float = 100) -> Results:
    return await evaluate_questions(Session(Scripted(change), tmp_path, bound), CASES, PAIRS)


def test_there_are_three_requests_on_each_of_seven_passages() -> None:
    texts = {text.name: text for text in load_texts(TEXTS)}
    stories = {story.name: story for story in load_stories(STORIES)}

    assert len(CASES) == 21
    assert Counter(case.name for case in CASES) == Counter(dict.fromkeys([*texts, *stories], 3))
    for case in CASES:
        request = case.request
        assert (request.basic_questions, request.inferential_questions) == (3, 2)
        assert (request.youngest, request.oldest) == AGES[case.tier]
        assert not request.absent_before
        if case.name in texts:
            text = texts[case.name]
            passage = text.session_2
            summaries = {one.kind: one for one in text.summaries}
        else:
            story = stories[case.name]
            passage = story.last
            # The last one of a kind stays, so the first mistake wins when reversed.
            summaries = {one.kind: one for one in reversed(story.summaries)}
        assert request.passage == [passage]
        summary = summaries["mistake" if case.tier == "navigator" else "complete"]
        assert request.own_language == summary.language
        assert request.summary == (None if case.tier == "starter" else summary.text)


def test_a_text_has_no_earlier_notes_and_a_story_has_three() -> None:
    stories = {story.name for story in load_stories(STORIES)}

    for case in CASES:
        assert len(case.request.earlier) == (3 if case.name in stories else 0)
    adapter = TypeAdapter(list[contract.StoryNotes])
    for name in stories:
        held = adapter.validate_json((NOTES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        assert len(held) == 3


def test_each_quote_of_the_fixed_notes_is_in_the_story_up_to_its_reading_session() -> None:
    adapter = TypeAdapter(list[contract.StoryNotes])
    missing: list[str] = []
    for story in load_stories(STORIES):
        held = adapter.validate_json((NOTES_DIR / f"{story.name}.json").read_text(encoding="utf-8"))
        for number, notes in enumerate(held, start=1):
            text = " ".join(story.sessions[:number])
            read_so_far: list[Words] = [[(word, None) for word in quoted_words(text)]]
            missing.extend(
                f"{story.name}, reading session {number}: {note.quote}"
                for note in (*notes.events, *notes.characters, *notes.open_questions)
                if not quote_start(note.quote, read_so_far)[0]
            )

    assert missing == []


def test_the_names_of_a_run_are_split_over_the_texts_and_the_stories() -> None:
    both = load_cases(TEXTS, STORIES, NOTES_DIR, ("nl-easy", "en-orchard"))
    assert Counter(case.name for case in both) == {"nl-easy": 3, "en-orchard": 3}
    assert {case.name for case in load_cases(TEXTS, STORIES, NOTES_DIR, ("nl-easy",))} == {
        "nl-easy"
    }
    assert {case.name for case in load_cases(TEXTS, STORIES, NOTES_DIR, ("en-orchard",))} == {
        "en-orchard"
    }
    with pytest.raises(ValueError, match="no-such"):
        _ = load_cases(TEXTS, STORIES, NOTES_DIR, ("nl-easy", "no-such"))


def test_the_check_of_the_judge_has_twelve_questions_with_two_that_are_odd() -> None:
    questions = [question for passage in PAIRS for question in passage.questions]

    assert [len(passage.questions) for passage in PAIRS] == [4, 4, 4]
    assert len({question.question for question in questions}) == 12
    assert sorted(len(question.right) for question in questions) == [0, *[1] * 10, 2]


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("standing", "expected"),
    [
        (GOOD, ()),
        (replace(GOOD, judged_basic=54), ()),
        (replace(GOOD, judged_basic=55), ()),
        (replace(GOOD, judged_basic=53), ("basic",)),
        (replace(GOOD, judged_inferential=32), ()),
        (replace(GOOD, judged_inferential=33), ()),
        (replace(GOOD, judged_inferential=31), ("inferential",)),
        (replace(GOOD, one_right=95), ()),
        (replace(GOOD, one_right=96), ()),
        (replace(GOOD, one_right=94), ("one right",)),
        (replace(GOOD, usable=18), ()),
        (replace(GOOD, usable=19), ()),
        (replace(GOOD, usable=17), ("usable",)),
        (replace(GOOD, judged_basic=0, one_right=0), ("basic", "one right")),
    ],
)
def test_each_part_of_the_rule_has_its_threshold(
    standing: QuestionStanding, expected: tuple[str, ...]
) -> None:
    assert failed_parts(standing) == expected


@pytest.mark.requirement("EVAL-002")
def test_a_part_with_nothing_to_count_does_not_hold() -> None:
    none = QuestionStanding(0, 0, 0, 0, 0, 0, 0, 0, 0)

    assert failed_parts(none) == ("basic", "inferential", "one right", "usable")


async def test_a_judge_and_a_model_that_are_right_pass(tmp_path: Path) -> None:
    results = await run(tmp_path)

    assert results.checked.passes
    standing = results.standing()
    assert (standing.basic, standing.inferential, standing.questions) == (63, 42, 105)
    assert (standing.answers, standing.usable, standing.lacking) == (21, 21, 0)
    assert results.decision() == ()
    assert "writes a question of a stated kind" in render_questions(results)


def judge_wrong(changes: dict[str, dict[str, object]]) -> Change:
    """A judge that says something else of some questions of its check."""

    def changed(request: Request) -> Reply | None:
        if not of_check(request):
            return None
        held = [one.model_dump(mode="json") for one in judged(request.content).questions]
        for number, text, _ in asked(request.content):
            held[number - 1] |= changes.get(text, {})
        return ok(request, json.dumps({"questions": held}))

    return changed


def texts_of_check(number: int) -> list[str]:
    return [text for text, one in ASKED_OF_CHECK.items() if len(one.right) == 1][:number]


async def test_one_wrong_option_in_the_check_of_the_judge_stops_the_run(tmp_path: Path) -> None:
    (text,) = texts_of_check(1)
    model = Scripted(judge_wrong({text: {"right": []}}))

    results = await evaluate_questions(Session(model, tmp_path, 100), CASES, PAIRS)

    assert not results.checked.passes
    assert results.decision() is None
    assert len(model.requests) == len(PAIRS)
    assert "Nothing is decided" in render_questions(results)


async def test_one_wrong_kind_in_the_check_of_the_judge_goes_on(tmp_path: Path) -> None:
    (text,) = texts_of_check(1)
    other = "basic" if ASKED_OF_CHECK[text].kind == "inferential" else "inferential"

    results = await run(tmp_path, judge_wrong({text: {"kind": other}}))

    assert results.checked.passes
    assert results.decision() == ()


async def test_two_wrong_kinds_in_the_check_of_the_judge_stop_the_run(tmp_path: Path) -> None:
    changes: dict[str, dict[str, object]] = {
        text: {"kind": "basic" if ASKED_OF_CHECK[text].kind == "inferential" else "inferential"}
        for text in texts_of_check(2)
    }

    results = await run(tmp_path, judge_wrong(changes))

    assert not results.checked.passes
    assert results.decision() is None


async def test_the_judge_sees_no_kind_no_marked_option_and_no_notes(tmp_path: Path) -> None:
    model = Scripted()

    _ = await evaluate_questions(Session(model, tmp_path, 100), CASES, PAIRS)

    judging = [one for one in model.requests if one.model == JUDGE]
    assert len(judging) == len(PAIRS) + len(CASES)
    for request in judging[len(PAIRS) :]:
        assert (request.model, request.effort) == (JUDGE, "low")
        assert re.findall(r"<(\w+)>", request.content) == ["passage", "questions"]
        assert "basic" not in request.content
        assert "inferential" not in request.content
        assert "answer" not in tag(request.content, "questions")
    # The marked option does not keep its place.
    places = {
        next(letter for letter, option in options.items() if option == "yes it is")
        for request in judging[len(PAIRS) :]
        for _, _, options in asked(request.content)
    }
    assert places == {"a", "b", "c"}
    # The order mixes the kinds, and it is the same for each answer.
    orders = {
        tuple(text.split()[0] for _, text, _ in asked(request.content))
        for request in judging[len(PAIRS) :]
    }
    assert orders == {("Why", "Who", "Who", "Why", "Who")}


async def test_no_request_asks_for_notes_and_each_asks_as_the_worker(tmp_path: Path) -> None:
    model = Scripted()

    _ = await evaluate_questions(Session(model, tmp_path, 100), CASES, PAIRS)

    assert {one.answer for one in model.requests} == {Check, Judgement}
    asking = [one for one in model.requests if one.answer is Check]
    assert len(asking) == len(CASES)
    assert {(one.model, one.effort, one.max_tokens) for one in asking} == {
        (DEFAULT_MODEL, EFFORT, MAX_TOKENS)
    }


@pytest.mark.requirement("EVAL-002")
async def test_no_answer_no_judgement_and_an_unusable_one_are_apart(tmp_path: Path) -> None:
    first, second, third = (case.content() for case in CASES[:3])

    def change(request: Request) -> Reply | None:
        if request.content == first:
            return Reply("service_error")
        if request.content == second:
            return Reply("cut")
        judging_third = tag(request.content, "passage") == tag(third, "passage")
        if request.answer is Judgement and not of_check(request) and judging_third:
            return ok(request, Judgement(questions=()).model_dump_json())
        return None

    session = Session(Scripted(change), tmp_path, 100, pause=_no_pause)
    results = await evaluate_questions(session, CASES[:3], PAIRS)

    assert Counter(outcome.state for outcome in results.outcomes) == {
        "unanswered": 1,
        "unusable": 1,
        "unjudged": 1,
    }
    standing = results.standing()
    assert (standing.answers, standing.usable, standing.questions) == (1, 0, 0)
    report = render_questions(results)
    assert "Without an answer: 1." in report
    assert "Without a judgement: 1." in report
    assert "Not usable: 1." in report


async def _no_pause(_: float) -> None:
    return None


def cut(_: Request) -> Reply:
    return Reply("cut")


def one_kind_missing(request: Request) -> Reply:
    check = written(request.content).model_copy(update={"inferential_questions": ()})
    return ok(request, check.model_dump_json())


def quotes_from_nowhere(request: Request) -> Reply:
    held = written(request.content)
    basic = tuple(
        one.model_copy(update={"passage_quote": "no such words here at all"})
        for one in held.basic_questions
    )
    return ok(request, held.model_copy(update={"basic_questions": basic}).model_dump_json())


@pytest.mark.parametrize("change", [cut, one_kind_missing, quotes_from_nowhere])
async def test_an_answer_that_is_not_usable_is_not_judged(
    tmp_path: Path, change: Callable[[Request], Reply]
) -> None:
    model = Scripted(first_cases(change, 1))

    results = await evaluate_questions(Session(model, tmp_path, 100), CASES, PAIRS)

    assert len([one for one in model.requests if one.model == JUDGE]) == len(PAIRS) + 20
    standing = results.standing()
    assert (standing.answers, standing.usable, standing.lacking) == (21, 20, 0)


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(("without", "decided"), [(2, True), (3, False)])
async def test_more_than_two_without_an_answer_decide_nothing(
    tmp_path: Path, without: int, *, decided: bool
) -> None:
    change = first_cases(lambda _: Reply("timed_out"), without)

    results = await run(tmp_path, change)

    assert results.standing().lacking == without
    assert (results.decision() is not None) is decided
    assert ("Nothing is decided" in render_questions(results)) is not decided


async def test_a_run_on_some_passages_decides_nothing(tmp_path: Path) -> None:
    results = await evaluate_questions(Session(Scripted(), tmp_path, 100), CASES[:6], PAIRS)

    assert results.standing().lacking == 15
    assert results.decision() is None


@pytest.mark.requirement("EVAL-001")
async def test_the_bound_stops_the_run_and_no_decision_follows(tmp_path: Path) -> None:
    results = await run(tmp_path, bound=0.6)

    assert results.stopped
    assert results.spent <= 0.6
    assert results.decision() is None
    report = render_questions(results)
    assert "stopped at its bound of $0.60" in report
    assert "Nothing is decided" in report


@pytest.mark.requirement("EVAL-003")
async def test_the_report_names_what_fails_and_lists_each_dispute(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if request.answer is not Judgement or of_check(request):
            return None
        held = [one.model_dump(mode="json") for one in judged(request.content).questions]
        for number, text, options in asked(request.content):
            if text == "Who did it 0?":
                held[number - 1] |= {"right": sorted(options)}
            if text == "Why did they 3?":
                held[number - 1] |= {"kind": "basic"}
        return ok(request, json.dumps({"questions": held}))

    results = await run(tmp_path, change)

    assert results.decision() == ("inferential", "one right")
    report = render_questions(results)
    assert "Fails: inferential questions judged inferential" in report
    assert "Fails: the marked option is the only one judged right" in report
    assert "basic questions judged basic: 63 of 63" in report
    assert len(results.disputes()) == 2 * len(CASES)
    assert report.count("Who did it 0?") == len(CASES)
    assert "Marked: " in report
    assert "Quote: " in report
    assert "Judged: basic, right: a, b, c" in report


async def test_findings_are_counted_and_not_decided_on(tmp_path: Path) -> None:
    def change(request: Request) -> Reply | None:
        if request.answer is not Check:
            return None
        check = written(request.content).model_dump(mode="json")
        check["misunderstandings"] = [
            {"explanation": "no", "summary_quote": "a", "passage_quote": "nowhere to be found"}
        ]
        return ok(request, json.dumps(check))

    results = await run(tmp_path, change)

    assert results.decision() == ()
    report = render_questions(results)
    # A request without a summary keeps no finding.
    assert "Misunderstandings named in complete summaries: 7." in report
    assert "Findings without a quote that is in the passage: 14." in report


def test_a_run_of_the_command_writes_its_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(
        ["--set", "questions", "--run", "one", "--texts", "nl-easy,en-orchard"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of the questions")
    assert report in capsys.readouterr().out


def test_a_case_holds_its_content() -> None:
    case: Case = CASES[0]

    assert tag(case.content(), "passage") == case.request.passage[0]
