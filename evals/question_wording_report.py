"""The results of a run on the rewording of questions as a Markdown page.

The passages are invented, so the page shows the questions.
"""

import statistics
from collections import Counter
from collections.abc import Iterator, Sequence

from dogear_worker.story_note_instructions import language_name
from evals.question_wording import (
    CANDIDATES,
    OWN,
    PRESENT,
    Candidate,
    Reworded,
    Text,
    WordingResults,
    text_of,
)
from evals.question_wording_decision import (
    DIRECTIONS,
    GAIN,
    LEAST_USABLE,
    MEDIAN_MS,
    MOST_CHANGED,
    MOST_LACKING,
    MOST_UNNATURAL,
    WHOLE_SET,
    Direction,
    Standing,
    Wording,
    decides,
    failed_parts,
)
from evals.question_wording_instructions import Judged
from evals.report import table

FAULTS = ("translated", "word", "reference", "other")
LIMITS = (
    "The passages are short and invented. A model judges a model, and the judge of the wording "
    "is lenient rather than strict. Only Dutch and English are asked. No request has a summary, "
    "words or notes of an earlier reading session. Each request is sent once, without the second "
    "attempt of the worker. Whether a reworded question still has one right option is judged by "
    "comparing it with the question before, not against the passage."
)


def stop(results: WordingResults) -> Iterator[str]:
    if results.rejected:
        said = f"The service rejected a request ({results.rejected}), so the run ended."
    elif results.stopped:
        said = (
            f"The run stopped at its bound of ${results.bound:.2f}. A run with the same name and "
            "a higher bound asks the rest."
        )
    else:
        return
    yield f"**{said}**"
    yield ""


def judge_check(results: WordingResults) -> Iterator[str]:
    held = results.check
    wording = ", ".join(
        f"wording in {own} {held.wording.get(own, (0, 0))[0]} of {held.wording.get(own, (0, 0))[1]}"
        for own in DIRECTIONS
    )
    said = "pass" if held.passes else "fail"
    yield (
        f"The judges {said} their check (at least 9 of 10 pairs right each): {wording}, "
        f"meaning {held.meaning[0]} of {held.meaning[1]}. No answer on {held.unanswered}."
    )


def _share(held: int, whole: int) -> str:
    return f"{held} of {whole}"


def _natural(wording: Wording) -> str:
    return ", ".join(
        f"{direction} {_share(wording.unnatural[direction], wording.questions[direction])}"
        for direction in DIRECTIONS
    )


def figures(results: WordingResults) -> Iterator[str]:
    present = results.present()
    standings = [results.standing(candidate) for candidate in CANDIDATES]
    head = ("Part", "Limit", f"`{PRESENT}`", *(f"`{one.name}`" for one in standings))

    def row(part: str, limit: str, of_present: str, shown: Sequence[str]) -> Sequence[str]:
        return (part, limit, of_present, *shown)

    def median(one: Standing) -> str:
        return "-" if one.median_ms is None else f"{one.median_ms} ms"

    rows = [
        row(
            "Not natural, by the language of the book",
            f"at most {MOST_UNNATURAL} of 100 in each",
            _natural(present),
            [_natural(one.wording) for one in standings],
        ),
        row(
            "Not natural, over both",
            f"a share of at most 1/{GAIN} of that of `{PRESENT}`",
            _share(present.all_unnatural, present.all_questions),
            [_share(one.wording.all_unnatural, one.wording.all_questions) for one in standings],
        ),
        row(
            "Changed",
            f"at most {MOST_CHANGED} of 100",
            "-",
            [_share(one.changed, one.wording.all_questions) for one in standings],
        ),
        row(
            "Usable rewordings",
            f"at least {LEAST_USABLE} of 100",
            "-",
            [_share(one.usable, one.asked) for one in standings],
        ),
        row("Median wait", f"at most {MEDIAN_MS} ms", "-", [median(one) for one in standings]),
        row("Cost of the rewordings", "", "-", [f"${one.cost:.2f}" for one in standings]),
    ]
    yield from table(head, rows)


def outcome(results: WordingResults) -> Iterator[str]:
    present = results.present()
    if not results.complete:
        yield "Nothing is decided."
        if not results.check.passes:
            yield "A judge did not pass its check."
        lacking = [(PRESENT, results.lacking())]
        lacking += [(one.name, results.lacking(one)) for one in CANDIDATES]
        for name, count in lacking:
            if not decides(count):
                yield (
                    f"`{name}`: {count} of its {WHOLE_SET} answers lack a reply or a judgement, "
                    f"more than {MOST_LACKING}."
                )
        return
    chosen = results.decision()
    yield "**No candidate holds.**" if chosen is None else f"**The choice: `{chosen.name}`.**"
    yield ""
    for candidate in CANDIDATES:
        failed = failed_parts(results.standing(candidate), present)
        yield f"- `{candidate.name}` {f'fails {", ".join(failed)}' if failed else 'holds'}."


def _all_judgements(results: WordingResults, candidate: Candidate | None) -> list[Judged]:
    if candidate is None:
        return [each for _, judgements in results.judged_written() for each in judgements]
    return [each for _, judgements, _ in results.judged_reworded(candidate) for each in judgements]


def faults(results: WordingResults) -> Iterator[str]:
    head = ("Variant", *FAULTS)
    names: list[tuple[str, Candidate | None]] = [(PRESENT, None)]
    names += [(one.name, one) for one in CANDIDATES]
    rows = [
        (
            f"`{name}`",
            *(
                str(sum(each.fault == fault for each in _all_judgements(results, candidate)))
                for fault in FAULTS
            ),
        )
        for name, candidate in names
    ]
    yield from table(head, rows)


def changes(results: WordingResults) -> Iterator[str]:
    for candidate in CANDIDATES:
        held = [one for one in results.of(candidate) if one.state != "unanswered"]
        questions = sum(len(one.questions) for one in held)
        yield (
            f"- `{candidate.name}` changed {sum(len(one.changed) for one in held)} of "
            f"{questions} questions."
        )


def _shown(text: Text) -> str:
    question, options = text
    return f"{question} [{' | '.join(options)}]"


def not_natural(results: WordingResults) -> Iterator[str]:
    """Each text that is judged not natural, with the variants that hold it."""
    held: dict[tuple[Direction, Text], set[str]] = {}
    for written in results.written:
        for asked in written.questions:
            held.setdefault((written.case.language, text_of(asked)), set()).add(PRESENT)
    for one in results.reworded:
        for asked in one.questions:
            key = (one.written.case.language, text_of(asked))
            held.setdefault(key, set()).add(one.candidate.name)
    for (direction, text), names in sorted(held.items()):
        judgement = results.judgements.get((direction, text))
        if judgement is None or judgement.natural:
            continue
        asked_in = language_name(OWN[direction])
        yield f"- In {asked_in}, of {'; '.join(sorted(names))}: {_shown(text)}"
        yield f"  - {judgement.fault}: {judgement.reason}"


def _changed(results: WordingResults, one: Reworded) -> Iterator[str]:
    direction = one.written.case.language
    for before, after in one.changed:
        compared = results.comparisons.get((direction, before, after))
        if compared is None or compared.same:
            continue
        yield f"- `{one.candidate.name}`, {one.written.case.name}: {_shown(before)}"
        yield f"  - after: {_shown(after)}"
        yield f"  - {compared.fault}: {compared.reason}"


def judged_changed(results: WordingResults) -> Iterator[str]:
    for one in results.reworded:
        yield from _changed(results, one)


def left_out(results: WordingResults) -> Iterator[str]:
    states = Counter(one.state for one in results.written)
    yield (
        f"`{PRESENT}`: {states['unanswered']} without a reply, {states['unusable']} not usable, "
        f"{results.lacking()} of {WHOLE_SET} lack a reply or a judgement."
    )
    for candidate in CANDIDATES:
        states = Counter(one.state for one in results.of(candidate))
        yield (
            f"`{candidate.name}`: {states['unanswered']} without a reply, "
            f"{states['unusable']} not usable, {results.lacking(candidate)} of {WHOLE_SET} lack "
            "a reply or a judgement."
        )
    reasons = Counter(
        (one.candidate.name, one.reason) for one in results.reworded if one.reason
    ) + Counter((PRESENT, one.reason) for one in results.written if one.reason)
    for (name, reason), count in sorted(reasons.items()):
        yield f"- {name}: {reason}, {count}"


def cost_and_waits(results: WordingResults) -> Iterator[str]:
    steps: dict[str, list[tuple[float, float]]] = {}
    for step, row in results.rows:
        steps.setdefault(step, []).append((row.cost, row.seconds))
    for step, held in steps.items():
        waits: Sequence[float] = [seconds for _, seconds in held]
        yield (
            f"- {step}: ${sum(cost for cost, _ in held):.2f}, wait median "
            f"{statistics.median(waits):.0f} s, slowest {max(waits):.0f} s."
        )


def render_question_wording(results: WordingResults) -> str:
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    lines = [
        "# Evaluation of the rewording of questions",
        "",
        *stop(results),
        *judge_check(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *figures(results),
        "",
        *outcome(results),
        "",
        "## Why questions are not natural",
        "",
        *faults(results),
        "",
        *changes(results),
        "",
        "## Questions that are judged not natural",
        "",
        *(list(not_natural(results)) or ["None."]),
        "",
        "## Questions that are judged changed",
        "",
        *(list(judged_changed(results)) or ["None."]),
        "",
        "## Answers that do not count",
        "",
        *left_out(results),
        "",
        "## Cost and waits",
        "",
        *(list(cost_and_waits(results)) or ["None."]),
        "",
        "## Requests without an answer",
        "",
        *(failures or ["None."]),
        "",
        "## Limits",
        "",
        LIMITS,
    ]
    return "\n".join(lines) + "\n"
