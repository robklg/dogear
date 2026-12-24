"""The results of a run on memory as Markdown pages."""

import hashlib
from collections import Counter
from collections.abc import Iterator, Sequence
from string import ascii_uppercase

from evals.decision import REPETITIONS_NEEDED
from evals.memory import (
    BOOK_WORDS,
    MEMORIES,
    NONE,
    MemoryResults,
    MemoryRounds,
    accused_cases,
    found_by_case,
)
from evals.memory_decision import measures_memory
from evals.report import table
from evals.run import REPETITIONS
from evals.story_cases import Story

LIMITS = (
    "Nine faults in three stories separate only large differences, and a model wrote the stories "
    "and the summaries. The results are a first choice, not a proof."
)


def outcome(results: MemoryResults) -> Iterator[str]:
    if results.repetitions() < REPETITIONS_NEEDED:
        yield "No winner: a choice needs two complete repetitions."
        return
    choice = results.choice()
    none = choice.standings.get(NONE.name)
    others = [held for name, held in choice.standings.items() if name != NONE.name]
    if results.winner:
        yield f"Winner by the decision rule: **{results.winner}**."
    elif none is None:
        yield "No winner: the checks without a memory have too few answers."
    elif not measures_memory(none, others):
        yield "No winner: the set does not measure memory, as the check does as well without one."
    else:
        yield "No winner: no memory finds 70 % of the faults with one false accusation at most."
    yield ""
    yield f"The choice compares the {choice.cases} cases that each of its memories answered."
    if choice.left_out:
        yield f"Left out for too few answers: {', '.join(choice.left_out)}."


def faults_by(results: MemoryResults, rounds: MemoryRounds, *, by_story: bool) -> str:
    kinds = {
        one.case: one.kind for held in results.checks.values() for checks in held for one in checks
    }
    counts: dict[str, list[bool]] = {}
    for case, found in found_by_case(rounds).items():
        counts.setdefault(case[0] if by_story else kinds[case], []).append(found)
    return ", ".join(f"{name} {sum(held)}/{len(held)}" for name, held in sorted(counts.items()))


def memories(results: MemoryResults) -> Iterator[str]:
    rows: list[list[str]] = []
    details: list[list[str]] = []
    standings = {held.name: held for held in results.standings()}
    for memory in MEMORIES:
        held = standings.get(memory.name)
        if held is None:
            continue
        rounds = results.checks[memory.name]
        asked = [one for (name, _), one in results.asked.items() if name == memory.name]
        questions = sum(len(one.quiz.questions) for one in asked)
        rows.append(
            [
                memory.name,
                f"{held.found} of {held.faults}",
                str(held.accused),
                f"{sum(one.deep() for one in asked)} of {questions}",
                f"{sum(one.supported() for one in asked)} of {questions}",
                f"${results.notes_cost(memory):.4f}",
                f"${results.check_cost(memory):.4f}",
                f"${held.cost:.4f}",
            ]
        )
        checks = [one for held_round in rounds for one in held_round]
        accused = sorted(f"{story} {number + 1}" for story, number in accused_cases(rounds))
        found = [one.score.found for one in checks if one.score and one.score.found is not None]
        faultless = [one.score for one in checks if one.score and one.score.found is None]
        details.append(
            [
                memory.name,
                faults_by(results, rounds, by_story=False),
                faults_by(results, rounds, by_story=True),
                f"{sum(found)} of {len(found)}",
                ", ".join(accused) or "none",
                str(sum(one.listed_as_missing for one in faultless)),
                str(sum(one.score is None for one in checks)),
            ]
        )
    yield from table(
        (
            "Memory",
            "Faults found",
            "Falsely accused",
            "Reason, feeling or link, supported",
            "Supported questions",
            "Notes per session",
            "Check",
            f"Both, late in {BOOK_WORDS:,} words (estimate)",
        ),
        rows,
    )
    yield ""
    yield from table(
        (
            "Memory",
            "Found by kind",
            "Found by story",
            "Found in single checks",
            "Accused summaries",
            "Missing from faultless summaries",
            "Without score",
        ),
        details,
    )


def unusable_questions(results: MemoryResults) -> Iterator[str]:
    lacking = results.without_questions()
    if not lacking:
        return
    yield "## Stories without usable questions"
    yield ""
    yield "A story in this list counts for no memory where questions decide a tie."
    yield ""
    yield from (f"- {name}: {', '.join(stories)}" for name, stories in lacking.items())
    yield ""


def stop(results: MemoryResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Only complete repetitions are counted."
    yield ""


def render_memory(results: MemoryResults) -> str:
    right, total = results.judged
    judged = (
        f"The judge was right on {right} of {total} pairs, and gave no answer on "
        f"{results.unanswered}. It needs 90 %."
    )
    repetitions = f"Complete repetitions: {results.repetitions()} of {REPETITIONS}."
    lines = [
        "# Evaluation of memory",
        "",
        *stop(results),
        judged,
        f"{repetitions} Cost: ${results.spent:.2f}.",
        "",
        *outcome(results),
        "",
        *memories(results),
        "",
        *unusable_questions(results),
        "## Requests without an answer",
        "",
    ]
    counts = Counter((row.label, row.status) for row in results.failures)
    lines += [f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())]
    lines += ["" if counts else "None.", "", "## Limits", "", LIMITS]
    return "\n".join(lines) + "\n"


def unlabelled(results: MemoryResults, story: Story) -> list[tuple[str, str]]:
    """A letter for each memory with questions, in an order that says nothing about it."""
    names = [memory.name for memory in MEMORIES if (memory.name, story.name) in results.asked]

    def place(name: str) -> str:
        return hashlib.sha256(f"{story.name} {name}".encode()).hexdigest()

    return list(zip(ascii_uppercase, sorted(names, key=place), strict=False))


def side_by_side(results: MemoryResults, story: Story) -> str:
    """The notes and the questions of each memory for a person to judge, without its name."""
    lines = [f"# {story.name}: what each memory holds and asks", ""]
    for letter, name in unlabelled(results, story):
        held = results.held[name, story.name]
        lines += [f"## {letter}", "", "### Questions", ""]
        for number, one in enumerate(results.asked[name, story.name].quiz.questions, start=1):
            lines += [f"{number}. {one.question}", f"   Answer: {one.answer}"]
        lines += ["", "### Holds of the earlier reading sessions", ""]
        if not held:
            lines += ["Nothing.", ""]
        elif held == story.earlier:
            lines += ["The whole text.", ""]
        else:
            for number, notes in enumerate(held, start=1):
                lines += [f"Reading session {number}", "", notes, ""]
    return "\n".join(lines)


def names_of_letters(results: MemoryResults, stories: Sequence[Story]) -> str:
    lines = [
        f"- {story.name} {letter}: {name}"
        for story in stories
        for letter, name in unlabelled(results, story)
    ]
    return "\n".join(["# Which memory each letter is", "", *lines]) + "\n"
