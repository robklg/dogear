"""The results of a run as a Markdown page."""

from collections import Counter
from collections.abc import Iterator, Sequence

from evals.decision import REPETITIONS_NEEDED
from evals.run import (
    CONFIGURATIONS,
    REPETITIONS,
    Results,
    Rounds,
    found_by_case,
    seconds_of,
    short,
    standing,
)

LIMITS = (
    "The few faults of this set separate only large differences. The results are a first "
    "choice, not a proof. Each candidate ran at effort medium."
)


def table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> Iterator[str]:
    yield "| " + " | ".join(head) + " |"
    yield "|" + "---|" * len(head)
    for row in rows:
        yield "| " + " | ".join(row) + " |"


def by_group(rounds: Rounds, part: int) -> str:
    """Faults found by text (part 0) or by kind (part 1)."""
    found = found_by_case(rounds)
    groups = sorted({case[part] for case in found})
    return ", ".join(
        f"{group} {sum(value for case, value in found.items() if case[part] == group)}/"
        f"{sum(case[part] == group for case in found)}"
        for group in groups
    )


def configurations(results: Results) -> Iterator[str]:
    rows: list[list[str]] = []
    details: list[list[str]] = []
    for one in CONFIGURATIONS:
        rounds = results.checks.get(one.name)
        if not rounds:
            continue
        held = standing(one.name, rounds, results.notes_cost(one.notes))
        checks = [checked for checks in rounds for checked in checks]
        rows.append(
            [
                one.name,
                f"{held.found} of {held.faults}",
                str(held.accused),
                str(held.needless),
                f"{held.seconds:.0f} s / {max(seconds_of(rounds), default=0.0):.0f} s",
                f"${results.notes_cost(one.notes):.4f}",
                f"${held.cost - results.notes_cost(one.notes):.4f}",
                f"${held.cost:.4f}",
            ]
        )
        unfounded = sum(checked.score.unfounded for checked in checks if checked.score)
        unscored = sum(checked.score is None for checked in checks)
        listed = sum(checked.score.listed_as_missing for checked in checks if checked.score)
        details.append(
            [
                one.name,
                by_group(rounds, 1),
                by_group(rounds, 0),
                str(listed),
                str(unfounded),
                str(unscored),
            ]
        )
    head = (
        "Configuration",
        "Faults found",
        "Falsely accused",
        "Needless questions",
        "Wait median / slowest",
        "Notes per session",
        "Check",
        "Both",
    )
    yield from table(head, rows)
    yield ""
    head = (
        "Configuration",
        "Found by kind",
        "Found by text",
        "Missing from complete summaries",
        "Unfounded quotes",
        "Without score",
    )
    yield from table(head, details)


def outcome(results: Results) -> Iterator[str]:
    if not any(results.checks.values()):
        yield "No winner: no repetition is complete."
        return
    if results.repetitions() < REPETITIONS_NEEDED:
        yield "No winner: a choice needs complete repetitions, and there are fewer than two."
        return
    choice = results.choice()
    if results.winner:
        yield f"Winner by the decision rule: **{results.winner.name}**."
    elif not choice.standings:
        yield "No winner: every configuration has too few answers."
    else:
        yield "No winner: no configuration finds 70 % of the faults."
    yield ""
    yield f"The choice compares the {choice.cases} cases that each of its configurations answered."
    if choice.left_out:
        yield f"Left out for too few answers: {', '.join(choice.left_out)}."


def stop(results: Results) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Only complete repetitions are counted."
    yield ""


def judge(results: Results) -> Iterator[str]:
    right, total = results.judged
    yield f"The judge was right on {right} of {total} pairs."
    if 10 * right >= 9 * total:
        return
    if results.unanswered:
        yield f"It gave no answer on {results.unanswered}; a run with the same name asks again."
    else:
        yield "That is under 90 %, so no model was tested."


def render(results: Results) -> str:
    repetitions = results.repetitions()
    lines = [
        "# Evaluation",
        "",
        *stop(results),
        *judge(results),
        f"Complete repetitions: {repetitions} of {REPETITIONS}. Cost: ${results.spent:.2f}.",
        "",
        *outcome(results),
        "",
        *configurations(results),
        "",
    ]
    if results.coverage:
        lines += ["## Essential points in the notes", ""]
        lines += [
            f"- {short(model)}: {found} of {total}"
            for model, (found, total) in results.coverage.items()
        ]
        lines += [""]
    if results.winner and results.without_earlier:
        held = standing("", results.without_earlier, results.notes_cost(results.winner.notes))
        figures = (
            f"{held.found} of {held.faults} faults found, {held.accused} falsely accused, "
            f"{held.needless} needless questions, over {len(results.without_earlier)} repetitions."
        )
        lines += ["## The winner without earlier key points", "", figures, ""]
    if results.languages:
        lines += ["## Questions in the languages of the mode", ""]
        lines += [
            f"- {mode}: {right} of {total}" for mode, (right, total) in results.languages.items()
        ]
        lines += [""]
    lines += ["## Requests without an answer", ""]
    counts = Counter((row.label, row.status) for row in results.failures)
    lines += [f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())]
    lines += ["" if counts else "None.", ""]
    lines += ["## Limits", "", LIMITS]
    return "\n".join(lines) + "\n"
