"""The results of a run on the dictionary as a Markdown page.

The passages are invented, so the page shows the explanations that are disputed.
It shows no text of an entry of the dictionary, which is under CC BY-SA.
"""

import statistics
from collections import Counter
from collections.abc import Iterator

from dogear_worker import rubrics
from evals.dictionary import DictionaryResults
from evals.dictionary_decision import (
    LEAST_GENERAL,
    LEAST_ORDINARY,
    LEAST_RARE,
    LEAST_USABLE,
    MOST_ADDS,
    MOST_BELOW,
    MOST_LACKING,
    MOST_LACKING_ALONE,
    Part,
    Standing,
    decides,
    missed,
)
from evals.models import JUDGE
from evals.report import table

# The name of each part, the variant that it is counted on and its bound.
PARTS: dict[Part, tuple[str, str]] = {
    "rare": (
        "rare words that fit",
        f"`with`: {LEAST_RARE} % or more, at most {MOST_BELOW} points below `without`",
    ),
    "several": (
        "words with several meanings that fit",
        f"`with`: at most {MOST_BELOW} points below `without`",
    ),
    "ordinary": (
        "ordinary words that fit",
        f"`with`: {LEAST_ORDINARY} % or more, at most {MOST_BELOW} points below `without`",
    ),
    "general with entries": (
        "general words with entries that fit",
        f"`with`: at most {MOST_BELOW} points below `without`",
    ),
    "adds": ("words of the passage that add", f"`with`: at most {MOST_ADDS} %"),
    "usable": ("usable entries", f"`with`: {LEAST_USABLE} % or more"),
    "general": ("general words that fit", f"`without`: {LEAST_GENERAL} % or more"),
}
LIMITS = (
    "The passages are short and invented, and a model judges the explanations of a model. A word "
    "whose key the judge knows wrongly counts wrongly. Each request is sent once, without the "
    "second attempt of the worker."
)


def stop(results: DictionaryResults) -> Iterator[str]:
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


def judge_check(results: DictionaryResults) -> Iterator[str]:
    held = results.checked
    yield (
        f"The judge ({JUDGE}) was right on the explanations of its check: fits "
        f"{held.right_fits} of {held.total}, names {held.right_names} and adds "
        f"{held.right_adds} of {held.of_passage}."
    )
    if held.unanswered:
        yield (
            f"It gave no judgement on {held.unanswered} of them; a run with the same name asks "
            "again."
        )


def counted(standing: Standing, part: Part) -> str:
    held, whole = {
        "rare": (standing.rare_fits, standing.rare),
        "several": (standing.several_fits, standing.several),
        "ordinary": (standing.ordinary_fits, standing.ordinary),
        "general with entries": (standing.general_fits, standing.general),
        "adds": (standing.passage_adds, standing.passage),
        "usable": (standing.usable, standing.entries),
        "general": (standing.general_fits, standing.general),
    }[part]
    return f"{held} of {whole}"


def figures(results: DictionaryResults) -> Iterator[str]:
    head = ("Part", "Bound", *(f"`{variant}`" for variant in results.variants))
    rows = [
        (name, bound, *(counted(results.standing(variant), part) for variant in results.variants))
        for part, (name, bound) in PARTS.items()
    ]
    yield f"Instructions: {rubrics.VERSION}."
    yield ""
    yield from table(head, rows)


def outcome(results: DictionaryResults) -> Iterator[str]:
    if results.not_measured:
        yield f"**The dictionary is not measured: {results.not_measured}.**"
        yield "Only `general` is decided."
        yield ""
    failed = results.decision()
    if failed is None:
        yield "Nothing is decided."
        most = MOST_LACKING_ALONE if results.not_measured else MOST_LACKING
        if not results.checked.passes:
            yield "The judge did not pass its check."
        elif not decides(results.lacking(), alone=bool(results.not_measured)):
            yield (
                f"{results.lacking()} of the {results.whole_set()} answers lack an answer or a "
                f"judgement, more than {most}."
            )
        return
    if failed:
        yield "**The rule does not hold.**"
        yield ""
        yield from (f"Fails: {PARTS[part][0]}." for part in failed)
        return
    yield "**Every part that is decided holds.**"


def help_given(results: DictionaryResults) -> Iterator[str]:
    given = results.help()
    if given is None:
        yield "Not measured."
        return
    yield f"**help: {given}**"
    yield ""
    words = [
        f"- {case}, {word}: wrong `without` in {tally.wrong_without}, right `with` in "
        f"{tally.right_with}"
        for (case, word), tally in results.tallies().items()
        if missed(tally)
    ]
    yield "Missed words:"
    yield from words or ["None."]


def left_out(results: DictionaryResults) -> Iterator[str]:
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


def disputed(results: DictionaryResults) -> Iterator[str]:
    def yes(*, held: bool) -> str:
        return "yes" if held else "no"

    # One explanation that is said in several repetitions is shown once.
    shown = dict.fromkeys(
        (
            answer.variant,
            answer.case.name,
            entry.key.word,
            entry.explanation,
            entry.key.meaning,
            f"fits {yes(held=judged.fits)}, adds {yes(held=judged.adds)}",
        )
        for answer, entry, judged in results.disputes()
    )
    if not shown:
        yield "None."
        yield ""
    for variant, name, word, explanation, meaning, judged_as in shown:
        yield f"### {variant}, {name}, {word}"
        yield ""
        yield f"Explanation: {explanation}"
        yield f"Key: {meaning}"
        yield f"Judged: {judged_as}"
        yield ""


def cost_and_waits(results: DictionaryResults) -> Iterator[str]:
    for variant in results.variants:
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


def render_dictionary(results: DictionaryResults) -> str:
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    without_entry = [f"- {case}, {word}" for case, word in results.without_entry]
    lines = [
        "# Evaluation of the dictionary",
        "",
        *stop(results),
        *judge_check(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *figures(results),
        "",
        *outcome(results),
        "",
        "## Help",
        "",
        *help_given(results),
        "",
        "## Words without an entry",
        "",
        *(without_entry or ["None." if not results.not_measured else "Not known."]),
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
