"""The results of a run on explanations as a Markdown page.

The passages are invented, so the page shows the explanations that are disputed.
"""

import statistics
from collections import Counter
from collections.abc import Iterator

from dogear_worker import rubrics
from evals.models import JUDGE
from evals.report import table
from evals.word_decision import (
    LEAST_DOING,
    LEAST_ORDINARY,
    LEAST_USABLE,
    MOST_ADDS,
    MOST_BELOW_PRESENT,
    MOST_LACKING,
    WHOLE_SET,
    Part,
    WordStanding,
    decides,
    failed_parts,
)
from evals.words import VARIANTS, WordResults

PARTS: dict[Part, tuple[str, str]] = {
    "doing": (
        "words that do something in their sentence: fit and name",
        f"{LEAST_DOING} % or more",
    ),
    "ordinary": ("ordinary words: fit", f"{LEAST_ORDINARY} % or more"),
    "against present": (
        "ordinary words: fit, against `present`",
        f"at most {MOST_BELOW_PRESENT} points lower",
    ),
    "adds": ("ordinary words: add", f"at most {MOST_ADDS} %"),
    "usable": ("usable entries", f"{LEAST_USABLE} % or more"),
}
LIMITS = (
    "The passages are short and invented, and a model judges the explanations of a model. Nobody "
    "measures whether a child reads an explanation easily. Each request is sent once, without the "
    "second attempt of the worker."
)


def stop(results: WordResults) -> Iterator[str]:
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


def judge_check(results: WordResults) -> Iterator[str]:
    held = results.checked
    yield (
        f"The judge ({JUDGE}) was right on the {held.total} explanations of its check: "
        f"fits {held.right_fits}, names {held.right_names}, adds {held.right_adds}."
    )
    if held.unanswered:
        yield (
            f"It gave no judgement on {held.unanswered} of them; a run with the same name asks "
            "again."
        )


def counted(standing: WordStanding, part: Part) -> str:
    held, whole = {
        "doing": (standing.doing_held, standing.doing),
        "ordinary": (standing.ordinary_fits, standing.ordinary),
        "against present": (standing.ordinary_fits, standing.ordinary),
        "adds": (standing.ordinary_adds, standing.ordinary),
        "usable": (standing.usable, standing.entries),
    }[part]
    return f"{held} of {whole}"


def figures(results: WordResults) -> Iterator[str]:
    head = (
        "Part",
        "Bound on `worker`",
        "`present` (assessment-3)",
        f"`worker` ({rubrics.VERSION})",
    )
    rows = [
        (name, bound, *(counted(results.standing(variant), part) for variant in VARIANTS))
        for part, (name, bound) in PARTS.items()
    ]
    yield from table(head, rows)


def outcome(results: WordResults) -> Iterator[str]:
    failed = results.decision()
    if failed is None:
        yield "Nothing is decided."
        if not results.checked.passes:
            yield "The judge did not pass its check."
        elif not decides(results.lacking()):
            yield (
                f"{results.lacking()} of the {WHOLE_SET} answers lack an answer or a judgement, "
                f"more than {MOST_LACKING}."
            )
        return
    if failed:
        yield "**The wording of the worker does not hold.**"
        yield ""
        yield from (f"Fails: {PARTS[part][0]}." for part in failed)
        return
    yield "**Every part holds.**"
    present = results.standing("present")
    if not failed_parts(present, present):
        yield "`present` passes too, so the set does not show the difference."


def left_out(results: WordResults) -> Iterator[str]:
    yield f"Without an answer: {results.count('unanswered')}."
    yield f"Without a judgement: {results.count('unjudged')}."
    unusable = Counter(
        (answer.variant, answer.case.name, entry.key.word)
        for answer in results.answers
        if answer.state != "unanswered"
        for entry in answer.entries
        if entry.explanation is None
    )
    yield f"Entries that are not usable: {sum(unusable.values())}."
    for (variant, name, word), count in sorted(unusable.items()):
        yield f"- {variant}, {name}, {word}: not usable, {count}"


def disputed(results: WordResults) -> Iterator[str]:
    def yes(*, held: bool) -> str:
        return "yes" if held else "no"

    # One explanation that is said in several repetitions is shown once.
    shown = dict.fromkeys(
        (
            answer.variant,
            answer.case.name,
            entry.key.word,
            entry.explanation,
            entry.key.here,
            (
                f"fits {yes(held=judged.fits)}, names {yes(held=judged.names)}, "
                f"adds {yes(held=judged.adds)}"
            ),
        )
        for answer, entry, judged in results.disputes()
    )
    if not shown:
        yield "None."
        yield ""
    for variant, name, word, explanation, here, judged_as in shown:
        yield f"### {variant}, {name}, {word}"
        yield ""
        yield f"Explanation: {explanation}"
        yield f"Key: {here}"
        yield f"Judged: {judged_as}"
        yield ""


def cost_and_waits(results: WordResults) -> Iterator[str]:
    for variant in VARIANTS:
        rows = [row for one, row in results.rows if one == variant]
        if rows:
            waits = [row.seconds for row in rows]
            yield (
                f"- `{variant}`: ${sum(row.cost for row in rows):.2f}, wait median "
                f"{statistics.median(waits):.0f} s, slowest {max(waits):.0f} s, tokens "
                f"{sum(row.input_tokens for row in rows)} in and "
                f"{sum(row.output_tokens for row in rows)} out."
            )
    judge = results.spent - sum(row.cost for _, row in results.rows)
    yield f"- The judge and requests without an answer: ${judge:.2f}."


def render_words(results: WordResults) -> str:
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    lines = [
        "# Evaluation of explanations",
        "",
        *stop(results),
        *judge_check(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *figures(results),
        "",
        *outcome(results),
        "",
        "## Requests and entries that do not count",
        "",
        *left_out(results),
        "",
        "## Disputed explanations",
        "",
        *disputed(results),
        "## Cost and waits",
        "",
        *cost_and_waits(results),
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
