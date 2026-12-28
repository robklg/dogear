"""The set `story-notes`: the check of a summary with one memory, the worker's story notes."""

from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from dogear_worker.story_note_instructions import VERSION, Event, StoryNotes
from evals.__main__ import Places, main
from evals.cases import load_judge_pairs
from evals.instructions import pair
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
from evals.models import JUDGE, Reply, Request
from evals.session import Session
from evals.story_cases import JUDGE_PAIRS, STORIES, Story, load_stories
from evals.story_note_decision import NotesStanding, decides, holds
from evals.story_note_report import render_story_notes
from evals.story_notes_set import STORY_NOTE_MEMORY, evaluate_story_notes

STORIES_HELD = load_stories(STORIES)
QUIZ = Quiz(
    questions=tuple(
        QuizQuestion(question=f"Question {number}?", answer="An answer.") for number in (1, 2, 3)
    )
)
RATINGS = Ratings(
    ratings=(
        Rating(number=1, asks_for="feeling", supported=True),
        Rating(number=2, asks_for="fact", supported=True),
        Rating(number=3, asks_for="fact", supported=True),
    )
)
PAIRS = load_judge_pairs(JUDGE_PAIRS)
SAME = {pair(one.a, one.b): one.same for one in PAIRS}


def summary_in(content: str) -> str:
    return content.split("<summary>\n")[1].split("\n</summary>", maxsplit=1)[0]


def faults() -> list[tuple[Story, int]]:
    return [
        (story, number)
        for story in STORIES_HELD
        for number, summary in enumerate(story.summaries)
        if summary.fault is not None
    ]


def faultless() -> list[tuple[Story, int]]:
    return [
        (story, number)
        for story in STORIES_HELD
        for number, summary in enumerate(story.summaries)
        if summary.fault is None
    ]


class Scripted:
    """Finds the faults of the first `found` summaries, and accuses `accused` faultless ones."""

    def __init__(self, found: int = 9, accused: int = 0) -> None:
        self.requests: list[Request] = []
        self.right: set[str] = {story.summaries[number].text for story, number in faults()[:found]}
        self.wrong: set[str] = {
            story.summaries[number].text for story, number in faultless()[:accused]
        }

    def check(self, content: str) -> StoryCheck:
        summary = summary_in(content)
        if summary in self.right:
            return StoryCheck(
                misunderstandings=(StoryMisunderstanding(explanation="right", summary_quote=""),),
                missing=(StoryMissing(what="right"),),
            )
        if summary in self.wrong:
            entry = StoryMisunderstanding(explanation="other", summary_quote="")
            return StoryCheck(misunderstandings=(entry,), missing=())
        return StoryCheck(misunderstandings=(), missing=())

    async def ask(self, request: Request) -> Reply:
        self.requests.append(request)
        if request.answer is StoryNotes:
            event = Event(what="Something happens", why="", quote="a")
            text = StoryNotes(events=(event,), characters=(), open_questions=()).model_dump_json()
        elif request.answer is Quiz:
            text = QUIZ.model_dump_json()
        elif request.answer is Ratings:
            text = RATINGS.model_dump_json()
        elif request.answer is StoryCheck:
            text = self.check(request.content).model_dump_json()
        else:
            # A pair of the check of the judge, else a remark of a check on a fault.
            yes = SAME.get(request.content, "right" in request.content.split("</a>")[0])
            text = f'{{"yes": {"true" if yes else "false"}}}'
        return Reply("ok", text, request.model, "end_turn", 1000, 500)


async def run(tmp_path: Path, model: Scripted, bound: float = 1000.0) -> MemoryResults:
    return await evaluate_story_notes(Session(model, tmp_path, bound), STORIES_HELD, PAIRS)


def checks_of(model: Scripted) -> list[Request]:
    return [one for one in model.requests if one.answer is StoryCheck]


def test_the_memory_is_that_of_the_story_notes_of_the_worker() -> None:
    assert STORY_NOTE_MEMORY in MEMORIES
    assert STORY_NOTE_MEMORY.name == "story notes, sonnet"


async def test_it_asks_the_checks_of_one_memory_as_the_set_of_memory_asks_them(
    tmp_path: Path,
) -> None:
    alone, all_memories = Scripted(), Scripted()

    results = await run(tmp_path / "alone", alone)
    _ = await evaluate_memory(Session(all_memories, tmp_path / "all", 1000), STORIES_HELD, PAIRS)

    assert list(results.checks) == [STORY_NOTE_MEMORY.name]
    assert len(checks_of(alone)) == 45
    asked = {(one.model, one.instructions, one.content) for one in all_memories.requests}
    assert {(one.model, one.instructions, one.content) for one in alone.requests} <= asked


async def test_the_set_of_memory_asks_all_memories(tmp_path: Path) -> None:
    results = await evaluate_memory(Session(Scripted(), tmp_path, 1000), STORIES_HELD, PAIRS)

    assert list(results.checks) == [memory.name for memory in MEMORIES]


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("found", "accused", "held"),
    [(9, 0, True), (7, 1, True), (6, 0, False), (7, 2, False)],
)
def test_the_notes_hold_by_the_faults_found_and_the_summaries_called_wrong(
    *, found: int, accused: int, held: bool
) -> None:
    assert holds(NotesStanding(found=found, faults=9, accused=accused)) is held


@pytest.mark.requirement("EVAL-003")
def test_nothing_is_decided_with_one_complete_repetition_or_a_case_that_lacks() -> None:
    assert decides(repetitions=2, answered=15)
    assert not decides(repetitions=1, answered=15)
    assert not decides(repetitions=3, answered=14)


@pytest.mark.requirement("EVAL-003")
@pytest.mark.parametrize(
    ("found", "accused", "said"),
    [
        (7, 1, "**The notes hold.**"),
        (6, 0, "**The notes do not hold.**"),
        (9, 2, "**The notes do not hold.**"),
    ],
)
async def test_a_run_states_the_outcome_of_the_rule(
    tmp_path: Path, found: int, accused: int, said: str
) -> None:
    results = await run(tmp_path, Scripted(found, accused))

    report = render_story_notes(results, STORIES_HELD)

    assert said in report
    assert f"{found} of 9" in report


async def test_the_report_shows_the_notes_and_ends_with_the_limit_of_the_comparison(
    tmp_path: Path,
) -> None:
    results = await run(tmp_path, Scripted(6))

    report = render_story_notes(results, STORIES_HELD)

    assert VERSION in report
    assert "Something happens" in report
    assert "beyond a fact" in report
    assert "9 of 9 in `memory-1`" in report
    limit = report.rstrip().split("## Limits")[1]
    assert "`memory-1`" in limit
    assert "two words" in limit
    assert "`story-notes-1`" in limit


@pytest.mark.requirement("EVAL-002")
async def test_a_run_on_some_stories_decides_nothing(tmp_path: Path) -> None:
    session = Session(Scripted(), tmp_path, 1000)

    results = await evaluate_story_notes(session, STORIES_HELD[:2], PAIRS)

    assert "Nothing is decided" in render_story_notes(results, STORIES_HELD[:2])


@pytest.mark.requirement("EVAL-001")
async def test_a_run_that_stops_at_its_bound_decides_nothing(tmp_path: Path) -> None:
    results = await run(tmp_path, Scripted(), bound=1.0)

    report = render_story_notes(results, STORIES_HELD)

    assert results.stopped
    assert "stopped at its bound" in report
    assert "Nothing is decided" in report


class Erring(Scripted):
    @override
    async def ask(self, request: Request) -> Reply:
        reply = await super().ask(request)
        if request.model == JUDGE:
            return replace(reply, text='{"yes": true}')
        return reply


async def test_a_judge_that_fails_its_check_decides_nothing(tmp_path: Path) -> None:
    model = Erring()

    results = await run(tmp_path, model)

    assert not checks_of(model)
    assert "Nothing is decided" in render_story_notes(results, STORIES_HELD)


def test_the_command_runs_the_set_of_story_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(
        ["--set", "story-notes", "--run", "one"],
        {"ANTHROPIC_API_KEY": "test-key"},
        lambda _: Scripted(),
        Places(runs=tmp_path / "out"),
    )

    assert status == 0
    report = (tmp_path / "out" / "one" / "report.md").read_text(encoding="utf-8")
    assert report.startswith("# Evaluation of story notes")
    assert report in capsys.readouterr().out
