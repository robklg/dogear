"""The results of a run on story notes as a Markdown page."""

from collections import Counter
from collections.abc import Iterator, Sequence

from dogear_worker.story_note_instructions import VERSION
from evals.memory import QUESTIONS, MemoryResults, accused_cases
from evals.memory_report import faults_by
from evals.run import REPETITIONS
from evals.story_cases import Story
from evals.story_note_decision import FAULTS, LEAST_FOUND, MOST_ACCUSED
from evals.story_notes_set import STORY_NOTE_MEMORY, notes_hold, standing

LIMITS = (
    "The limit of the faults found rests on `memory-1`, which was measured before two words of "
    "the stories changed and with an earlier format of the request. The notes of "
    "`story-notes-1` have no run on the present stories, so a failure may not come from the new "
    "notes alone. Nine faults in three stories separate only large differences, and a model "
    "wrote the stories and the summaries."
)


def stop(results: MemoryResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield said
    yield ""


def outcome(results: MemoryResults) -> Iterator[str]:
    held = notes_hold(results)
    if held is None:
        yield (
            "Nothing is decided. It needs a judge that passes, two complete repetitions, enough "
            "answers for every case and a run that ran to its end."
        )
        return
    yield "**The notes hold.**" if held else "**The notes do not hold.**"


def figures(results: MemoryResults) -> Iterator[str]:
    counted = standing(results)
    rounds = results.checks.get(STORY_NOTE_MEMORY.name, [])
    yield (
        f"Faults found: {counted.found} of {counted.faults} (at least {LEAST_FOUND} of {FAULTS})."
    )
    yield f"- by kind: {faults_by(results, rounds, by_story=False) or 'none'}"
    yield f"- by story: {faults_by(results, rounds, by_story=True) or 'none'}"
    accused = sorted(f"{story} {number + 1}" for story, number in accused_cases(rounds))
    yield (
        f"Faultless summaries called wrong: {counted.accused} (at most {MOST_ACCUSED}): "
        f"{', '.join(accused) or 'none'}."
    )
    asked = [one for (name, _), one in results.asked.items() if name == STORY_NOTE_MEMORY.name]
    yield (
        f"Supported questions beyond a fact: {sum(one.deep() for one in asked)} of "
        f"{QUESTIONS * len(asked)}, beside 9 of 9 in `memory-1`. It is not decided on."
    )


def notes(results: MemoryResults, stories: Sequence[Story]) -> Iterator[str]:
    for story in stories:
        held = results.held.get((STORY_NOTE_MEMORY.name, story.name))
        yield f"### {story.name}"
        yield ""
        if held is None:
            yield "No notes."
            yield ""
            continue
        for number, one in enumerate(held, start=1):
            yield f"Reading session {number}"
            yield ""
            yield one
            yield ""


def render_story_notes(results: MemoryResults, stories: Sequence[Story]) -> str:
    right, total = results.judged
    judged = (
        f"The judge was right on {right} of {total} pairs, and gave no answer on "
        f"{results.unanswered}. It needs 90 %."
    )
    repetitions = (
        f"Complete repetitions: {results.repetitions()} of {REPETITIONS}. "
        f"Version of the notes: `{VERSION}`. Cost: ${results.spent:.2f}."
    )
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    lines = [
        "# Evaluation of story notes",
        "",
        *stop(results),
        judged,
        repetitions,
        "",
        *outcome(results),
        "",
        *figures(results),
        "",
        "## Notes",
        "",
        *notes(results, stories),
        "## Requests without an answer",
        "",
        *(failures or ["None."]),
        "",
        "## Limits",
        "",
        LIMITS,
    ]
    return "\n".join(lines) + "\n"
