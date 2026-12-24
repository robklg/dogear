"""A whole run on the invented story, with a model that a test scripts."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import override

import pytest

from dogear_worker.story_note_instructions import (
    EFFORT,
    MAX_TOKENS,
    Character,
    Event,
    OpenQuestion,
    StoryNotes,
)
from evals.__main__ import Places, main
from evals.cases import JudgePair
from evals.instructions import KeyPoint, Notes, YesNo
from evals.memory import MEMORIES, MemoryResults, evaluate_memory
from evals.memory_instructions import (
    Quiz,
    QuizQuestion,
    Rating,
    Ratings,
    StoryCheck,
    StoryMissing,
    StoryMisunderstanding,
)
from evals.memory_report import names_of_letters, render_memory, side_by_side
from evals.models import HAIKU, SONNET, Reply, Request
from evals.session import Session
from evals.story_cases import load_story
from evals.tests.story_samples import (
    COMPLETE,
    MISSING,
    OWN_VIEW,
    SESSIONS,
    STOLEN,
    STRANGER,
    TEXTS,
    write_story,
)

PAIRS = (
    *(JudgePair(a=f"right {number}", b="a fault", same=True) for number in range(5)),
    *(JudgePair(a=f"other {number}", b="a fault", same=False) for number in range(5)),
)
POINT = "The key point of a session"
EVENT = "The event of a session"
KNOWS = StoryCheck(misunderstandings=(), missing=())
QUIZ_ANSWER = Quiz(
    questions=(
        QuizQuestion(question="Why did he weep?", answer="He was moved."),
        QuizQuestion(question="What hung on the door?", answer="A lantern."),
        QuizQuestion(question="Who came in?", answer="Tess."),
    )
)
RATINGS = (
    Rating(number=1, asks_for="feeling", supported=True),
    Rating(number=2, asks_for="fact", supported=True),
    Rating(number=3, asks_for="fact", supported=True),
)


def wrong(explanation: str, quote: str = "") -> StoryCheck:
    entry = StoryMisunderstanding(explanation=explanation, summary_quote=quote)
    return StoryCheck(misunderstandings=(entry,), missing=())


def with_memory(content: str) -> StoryCheck:
    """A check that knows the story, which it does only with a memory."""
    known = "<what_happened_before>" in content
    if MISSING in content:
        return StoryCheck(misunderstandings=(), missing=(StoryMissing(what="right"),))
    if known and (STOLEN in content or STRANGER in content):
        return wrong("right")
    return KNOWS


class Scripted:
    def __init__(self, checks: Callable[[Request], Reply | None] = lambda _: None) -> None:
        self.requests: list[Request] = []
        self.checks: Callable[[Request], Reply | None] = checks

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        match request.answer.__name__:
            case "YesNo":
                given: object = YesNo(yes="right" in request.content)
            case "Notes":
                given = Notes(key_points=(KeyPoint(point=POINT, quote=""),))
            case "StoryNotes":
                given = StoryNotes(
                    events=(Event(what=EVENT, why=f"as {request.model} says", quote=""),),
                    characters=(Character(who="Tess", what="is proud", quote=""),),
                    open_questions=(OpenQuestion(question="Who knew?", quote=""),),
                )
            case "Quiz":
                given = QUIZ_ANSWER
            case "Ratings":
                given = Ratings(ratings=RATINGS)
            case _:
                scripted = self.checks(request)
                if scripted:
                    return scripted
                given = with_memory(request.content)
        assert isinstance(given, YesNo | Notes | StoryNotes | Quiz | Ratings | StoryCheck)
        return Reply(
            "ok", given.model_dump_json(), request.model, "end_turn", 100, request.max_tokens
        )

    def asked(self, answer: type) -> list[Request]:
        return [request for request in self.requests if request.answer is answer]


async def run(tmp_path: Path, model: Scripted, bound: float = 1000.0) -> MemoryResults:
    if not (tmp_path / "stories").exists():
        _ = write_story(tmp_path / "stories")
    session = Session(model, tmp_path / "run", bound, clock=lambda: 0.0)
    return await evaluate_memory(session, (load_story(tmp_path / "stories" / "sample"),), PAIRS)


@pytest.mark.requirement("EVAL-003")
async def test_a_run_scores_each_memory_and_chooses_by_the_rule(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted())

    assert results.judged == (10, 10)
    assert [
        (one.name, one.found, one.faults, one.accused, one.deep) for one in results.standings()
    ] == [
        ("none", 1, 3, 0, 1),
        ("key points, haiku", 3, 3, 0, 1),
        ("story notes, haiku", 3, 3, 0, 1),
        ("story notes, sonnet", 3, 3, 0, 1),
        ("whole earlier text", 3, 3, 0, 1),
    ]
    # Each memory ties but in cost, and the whole text needs no writer.
    assert results.winner == "whole earlier text"


async def test_each_memory_reaches_the_check_and_nothing_else_differs(tmp_path: Path) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    checks = [one for one in model.asked(StoryCheck) if COMPLETE in one.content]
    assert len(checks) == 3 * len(MEMORIES)
    assert len({one.instructions for one in checks}) == 1
    assert {one.model for one in checks} == {SONNET}
    assert all(SESSIONS[3] in one.content for one in checks)
    assert sum("<what_happened_before>" not in one.content for one in checks) == 3
    assert sum(POINT in one.content for one in checks) == 3
    for writer in (HAIKU, SONNET):
        assert sum(f"{EVENT} (why: as {writer} says)" in one.content for one in checks) == 3
    assert sum(all(text in one.content for text in SESSIONS) for one in checks) == 3


async def test_notes_see_their_session_and_the_notes_before_and_never_a_summary(
    tmp_path: Path,
) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    written = model.asked(StoryNotes)
    assert {one.model for one in written} == {HAIKU, SONNET}
    assert {(one.effort, one.max_tokens) for one in written} == {(EFFORT, MAX_TOKENS)}
    assert all(sum(text in one.content for text in SESSIONS) == 1 for one in written)
    assert not any(SESSIONS[3] in one.content for one in written)
    assert not any(text in one.content for one in written for text in TEXTS)
    third = [one for one in written if SESSIONS[2] in one.content]
    assert all(one.content.count(EVENT) == 2 for one in third)
    assert [one.content.count(POINT) for one in model.asked(Notes)].count(2) == 3


async def test_a_remark_that_does_not_know_the_truth_finds_nothing(tmp_path: Path) -> None:
    def unsure(request: Request) -> Reply | None:
        if STOLEN not in request.content:
            return None
        answer = wrong("The text does not tell it.", "that she had stolen")
        return Reply("ok", answer.model_dump_json(), request.model, "end_turn", 1, 1)

    results = await run(tmp_path, Scripted(unsure))

    assert [one.found for one in results.standings()] == [1, 2, 2, 2, 2]


async def test_a_fair_view_of_the_child_that_is_called_wrong_counts_against_a_memory(
    tmp_path: Path,
) -> None:
    def strict(request: Request) -> Reply | None:
        if OWN_VIEW not in request.content:
            return None
        answer = wrong("He was not ashamed.")
        return Reply("ok", answer.model_dump_json(), request.model, "end_turn", 1, 1)

    results = await run(tmp_path, Scripted(strict))

    assert [one.accused for one in results.standings()] == [1] * 5


async def test_the_judge_of_the_questions_does_not_see_the_memory(tmp_path: Path) -> None:
    model = Scripted()

    _ = await run(tmp_path, model)

    # The five memories gave the same questions, so the judge is asked once.
    judged = model.asked(Ratings)
    assert len(judged) == 1
    assert "Why did he weep?" in judged[0].content
    assert EVENT not in judged[0].content


async def test_the_memory_grows_with_the_book_in_the_cost(tmp_path: Path) -> None:
    class Counting(Scripted):
        @override
        async def ask(self, request: Request) -> Reply:
            reply = await super().ask(request)
            return Reply("ok", reply.text, request.model, "end_turn", len(request.content), 1)

    results = await run(tmp_path, Counting())

    costs = {one.name: one.cost for one in results.standings()}
    assert costs["none"] == pytest.approx(results.check_cost(MEMORIES[0]))
    assert costs["whole earlier text"] > 100 * costs["none"]
    assert costs["story notes, haiku"] < costs["story notes, sonnet"]


async def test_a_continued_run_asks_nothing_twice(tmp_path: Path) -> None:
    first = await run(tmp_path, Scripted())
    model = Scripted()

    second = await run(tmp_path, model)

    assert model.requests == []
    assert second.standings() == first.standings()


@pytest.mark.requirement("EVAL-001")
async def test_a_run_at_its_bound_reports_complete_repetitions_only(tmp_path: Path) -> None:
    whole = await run(tmp_path / "whole", Scripted())

    results = await run(tmp_path / "part", Scripted(), bound=whole.spent * 0.7)

    assert results.stopped
    assert results.spent <= results.bound
    lengths = {len(rounds) for rounds in results.checks.values()}
    assert len(lengths) == 1
    assert max(lengths) < 3
    assert "stopped at its bound" in render_memory(results)


@pytest.mark.requirement("EVAL-002")
async def test_a_check_without_an_answer_is_reported_and_lowers_no_score(tmp_path: Path) -> None:
    def lost(request: Request) -> Reply | None:
        return Reply("timed_out") if STOLEN in request.content else None

    results = await run(tmp_path, Scripted(lost))

    assert [(one.found, one.faults) for one in results.standings()] == [(1, 2)] + [(2, 2)] * 4
    assert results.winner is None
    assert "timed_out" in render_memory(results)


@pytest.mark.requirement("EVAL-002")
@pytest.mark.parametrize(
    "unusable",
    [
        pytest.param(Ratings(ratings=RATINGS[:2]), id="a question without a rating"),
        pytest.param(Quiz(questions=QUIZ_ANSWER.questions[:2]), id="too few questions"),
        pytest.param(Quiz(questions=QUIZ_ANSWER.questions * 2), id="too many questions"),
    ],
)
async def test_unusable_questions_are_reported_and_count_for_no_memory(
    tmp_path: Path, unusable: Quiz | Ratings
) -> None:
    class Unusable(Scripted):
        @override
        async def ask(self, request: Request) -> Reply:
            reply = await super().ask(request)
            if request.answer is not type(unusable):
                return reply
            return Reply("ok", unusable.model_dump_json(), request.model, "end_turn", 1, 1)

    results = await run(tmp_path, Unusable())

    assert [one.deep for one in results.standings()] == [0] * 5
    report = render_memory(results)
    assert all(f"- {memory.name}: sample\n" in report for memory in MEMORIES)


async def test_a_judge_that_errs_too_often_stops_the_run(tmp_path: Path) -> None:
    class Agreeing(Scripted):
        @override
        async def ask(self, request: Request) -> Reply:
            self.requests.append(request)
            return Reply("ok", '{"yes": true}', request.model, "end_turn", 1, 1)

    model = Agreeing()

    results = await run(tmp_path, model)

    assert results.judged == (5, 10)
    assert len(model.requests) == 10
    assert "5 of 10" in render_memory(results)


async def test_a_person_compares_the_memories_without_their_names(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted())
    story = load_story(tmp_path / "stories" / "sample")

    page = side_by_side(results, story)

    assert not any(memory.name in page for memory in MEMORIES)
    assert [f"## {letter}\n" in page for letter in "ABCDEF"] == [True] * 5 + [False]
    assert page.count("Why did he weep?") == 5
    assert page.count("Nothing.") == 1
    assert page.count("The whole text.") == 1
    key = names_of_letters(results, (story,))
    assert all(memory.name in key for memory in MEMORIES)


def test_the_command_runs_the_set_of_memory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = write_story(tmp_path / "stories")
    pairs = tmp_path / "pairs.json"
    _ = pairs.write_text(json.dumps([pair.model_dump() for pair in PAIRS]), encoding="utf-8")
    places = Places(tmp_path / "out", stories=tmp_path / "stories", story_pairs=pairs)

    status = main(
        ["--set", "memory", "--run", "one", "--budget", "40"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        places,
    )

    assert status == 0
    directory = tmp_path / "out" / "one"
    report = (directory / "report.md").read_text(encoding="utf-8")
    assert "Winner" in report
    assert report in capsys.readouterr().out
    assert (directory / "sample.md").exists()
    assert (directory / "letters.md").exists()
