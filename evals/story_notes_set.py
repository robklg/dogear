"""The evaluation of story notes: `stories/` with one memory, the worker's notes.

Its requests are those of `SET=memory` for that memory, so the cases, the
pairs, the instructions and the judge are the same.
"""

from collections.abc import Sequence

from evals.cases import JudgePair
from evals.decision import ENOUGH
from evals.memory import (
    MEMORIES,
    MemoryResults,
    accused_cases,
    evaluate_memory,
    found_by_case,
    scores_of,
)
from evals.session import Session
from evals.story_cases import Story
from evals.story_note_decision import NotesStanding, decides, holds

(STORY_NOTE_MEMORY,) = (memory for memory in MEMORIES if memory.name == "story notes, sonnet")


async def evaluate_story_notes(
    session: Session, stories: Sequence[Story], pairs: Sequence[JudgePair]
) -> MemoryResults:
    return await evaluate_memory(session, stories, pairs, (STORY_NOTE_MEMORY,))


def standing(results: MemoryResults) -> NotesStanding:
    rounds = results.checks.get(STORY_NOTE_MEMORY.name, [])
    found = found_by_case(rounds)
    return NotesStanding(sum(found.values()), len(found), len(accused_cases(rounds)))


def notes_hold(results: MemoryResults) -> bool | None:
    """Whether the notes hold, or None where nothing is decided."""
    rounds = results.checks.get(STORY_NOTE_MEMORY.name, [])
    answered = sum(len(scores) >= ENOUGH for scores in scores_of(rounds).values())
    if (
        results.stopped
        or results.rejected
        or not decides(repetitions=results.repetitions(), answered=answered)
    ):
        return None
    return holds(standing(results))
