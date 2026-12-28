"""The results of a run on basic questions as a Markdown page.

The passages are invented, so the page shows the questions.
"""

import statistics
from collections import Counter
from collections.abc import Callable, Iterator, Sequence

from dogear_domain.accounts import TIERS
from dogear_worker import rubrics
from evals.basic_question_decision import (
    LEAST_FOLLOWED,
    LEAST_GUESSES,
    LEAST_SETTLED,
    LEAST_USABLE,
    MOST_ABOVE_PRESENT,
    MOST_GUESSED,
    MOST_LACKING,
    WHOLE_SET,
    BasicStanding,
    Part,
    decides,
    gain,
    summary_shift,
)
from evals.basic_questions import (
    TEXT_KINDS,
    WORDINGS,
    Answer,
    Asked,
    BasicResults,
    State,
    Wording,
)
from evals.models import SONNET
from evals.question_instructions import LETTERS
from evals.report import table

PARTS: dict[Part, tuple[str, str]] = {
    "followed": ("followed: answered right from the gist", f"{LEAST_FOLLOWED} % or more"),
    "followed without a story": (
        "followed without a story: the same, texts that inform or argue",
        f"{LEAST_FOLLOWED} % or more",
    ),
    "guessed": ("guessed: answered right without a text", f"at most {MOST_GUESSED} %"),
    "guessed against present": (
        "guessed, against `present`",
        f"at most {MOST_ABOVE_PRESENT} points higher",
    ),
    "usable": ("usable answers", f"{LEAST_USABLE} % or more"),
}
LIMITS = (
    "The passages are short and invented. A model answers in place of a reader. A gist is one "
    "person's choice of what a reader remembers. Three questions stand in one request, so one can "
    "help with another. Each request for questions is sent once, without the second attempt of "
    "the worker."
)


def stop(results: BasicResults) -> Iterator[str]:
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


def answering_check(results: BasicResults) -> Iterator[str]:
    held = results.check
    yield (
        f"The answering model ({SONNET}) answered as the key says on {held.right_settled} of "
        f"{held.settled} questions on a gist (at least {LEAST_SETTLED}) and on "
        f"{held.right_guesses} of {held.guesses} without a text (at least {LEAST_GUESSES})."
    )
    if held.unanswered:
        yield (
            f"{held.unanswered} requests of the check have no usable reply; a run with the same "
            "name asks again where none came."
        )


def counted(standing: BasicStanding, part: Part) -> str:
    held, whole = {
        "followed": (standing.followed, standing.questions),
        "followed without a story": (
            standing.followed_without_story,
            standing.without_story_questions,
        ),
        "guessed": (standing.guessed, standing.questions),
        "guessed against present": (standing.guessed, standing.questions),
        "usable": (standing.usable, standing.answers),
    }[part]
    return f"{held} of {whole}"


def figures(results: BasicResults) -> Iterator[str]:
    rows = [
        (name, bound, *(counted(results.standing(wording), part) for wording in WORDINGS))
        for part, (name, bound) in PARTS.items()
    ]
    head = (
        "Part",
        "Bound on `worker`",
        "`present` (assessment-5)",
        f"`worker` ({rubrics.VERSION})",
    )
    yield from table(head, rows)


def outcome(results: BasicResults) -> Iterator[str]:
    failed = results.decision()
    if failed is None:
        yield "Nothing is decided."
        if not results.check.passes:
            yield "The answering model did not pass its check."
            return
        for wording in WORDINGS:
            if not decides(results.lacking(wording)):
                yield (
                    f"`{wording}`: {results.lacking(wording)} of the {WHOLE_SET} answers lack a "
                    f"reply or a rating, more than {MOST_LACKING}."
                )
    elif failed:
        yield "**The wording of the worker does not hold.**"
        yield ""
        yield from (f"Fails: {PARTS[part][0]}." for part in failed)
    else:
        yield "**Every part holds.**"


def beside_the_parts(results: BasicResults) -> Iterator[str]:
    present, worker = (results.standing(wording) for wording in WORDINGS)
    said = gain(worker, present) if results.complete else "not decided"
    yield (
        f"gain: {said}. Followed: {present.followed} of {present.questions} with `present`, "
        f"{worker.followed} of {worker.questions} with `worker`."
    )
    yield ""
    yield "summary: the questions whose quote stands in the half that the summary tells."
    yield ""
    for wording in WORDINGS:
        with_it = results.told(wording, summarised=True)
        without = results.told(wording, summarised=False)
        shift = summary_shift(with_it, without) if results.complete else "not decided"
        yield (
            f"- `{wording}`: {shift}; {with_it[0]} of {with_it[1]} with "
            f"the summary, {without[0]} of {without[1]} without it."
        )


type Picked = Callable[[Answer, Asked], bool]


def shares(results: BasicResults, groups: Sequence[tuple[str, Picked]]) -> Iterator[str]:
    head = (
        "Questions",
        *(f"`{wording}` {what}" for wording in WORDINGS for what in ("followed", "guessed")),
    )
    rows: list[tuple[str, ...]] = []
    for name, picked in groups:
        row = [name]
        for wording in WORDINGS:
            held = [one for answer, one in results.questions(wording) if picked(answer, one)]
            row.append(f"{sum(one.followed for one in held)} of {len(held)}")
            row.append(f"{sum(one.guessed for one in held)} of {len(held)}")
        rows.append(tuple(row))
    yield from table(head, rows)


def not_decided_on(results: BasicResults) -> Iterator[str]:
    groups: list[tuple[str, Picked]] = [
        *(
            (f"text that {kind}", lambda answer, _, kind=kind: answer.case.text == kind)
            for kind in TEXT_KINDS
        ),
        *((tier, lambda answer, _, tier=tier: answer.case.tier == tier) for tier in TIERS),
        ("with the summary", lambda answer, _: answer.summarised),
        ("without the summary", lambda answer, _: not answer.summarised),
    ]
    yield from shares(results, groups)
    yield ""
    yield "The right option is the longest of the three (chance: 33 %):"
    yield ""
    for wording in WORDINGS:
        held = results.questions(wording)
        yield f"- `{wording}`: {sum(one.longest for _, one in held)} of {len(held)}"


def shown(one: Asked) -> Iterator[str]:
    yield one.text
    yield ""
    options = zip(LETTERS, one.options, strict=True)
    yield from (f"- {letter}) {option}" for letter, option in options)
    yield ""


def disputed(results: BasicResults) -> Iterator[str]:
    """Each question of `worker` that was not followed, or that was guessed."""
    held = [
        (answer, one)
        for answer, one in results.questions("worker")
        if not one.followed or one.guessed
    ]
    if not held:
        yield "None."
        yield ""
    for answer, one in held:
        summary = "with" if answer.summarised else "without"
        yield f"#### {answer.case.name}, {summary} the summary, repetition {answer.repetition}"
        yield ""
        yield from shown(one)
        yield f"Marked: {one.marked}. Quote: {one.quote}"
        yield f"from the gist: {one.from_gist}; without a text: {one.without_a_text}"
        yield ""


def side_by_side(results: BasicResults) -> Iterator[str]:
    """Both wordings, without a summary, first repetition, for a person to judge."""
    first: dict[tuple[str, Wording], Answer] = {
        (answer.case.name, answer.wording): answer
        for answer in results.answers
        if not answer.summarised and answer.repetition == 1
    }
    for name in dict.fromkeys(name for name, _ in first):
        yield f"### {name}"
        yield ""
        for wording in WORDINGS:
            answer = first.get((name, wording))
            yield f"**{wording}**"
            yield ""
            if answer is None or not answer.questions:
                yield "No questions."
                yield ""
                continue
            for one in answer.questions:
                yield from shown(one)
                yield f"Marked: {one.marked}."
                yield ""


def left_out(results: BasicResults) -> Iterator[str]:
    names: tuple[tuple[State, str], ...] = (
        ("unanswered", "Without an answer"),
        ("unrated", "Not rated"),
        ("unusable", "Not usable"),
    )
    for state, name in names:
        yield f"{name}: {sum(results.count(state, wording) for wording in WORDINGS)}."
    reasons = Counter(
        (answer.wording, answer.case.name, answer.reason)
        for answer in results.answers
        if answer.state == "unusable"
    )
    for (wording, name, reason), count in sorted(reasons.items()):
        yield f"- {wording}, {name}: {reason}, {count}"


def cost_and_waits(results: BasicResults) -> Iterator[str]:
    for wording in WORDINGS:
        rows = [row for one, row in results.rows if one == wording]
        if rows:
            waits = [row.seconds for row in rows]
            yield (
                f"- `{wording}`: ${sum(row.cost for row in rows):.2f}, wait median "
                f"{statistics.median(waits):.0f} s, slowest {max(waits):.0f} s, tokens "
                f"{sum(row.input_tokens for row in rows)} in and "
                f"{sum(row.output_tokens for row in rows)} out."
            )
    rest = results.spent - sum(row.cost for _, row in results.rows)
    yield f"- The answering model and requests without an answer: ${rest:.2f}."


def render_basic_questions(results: BasicResults) -> str:
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    lines = [
        "# Evaluation of basic questions",
        "",
        *stop(results),
        *answering_check(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *figures(results),
        "",
        *outcome(results),
        "",
        *beside_the_parts(results),
        "",
        "## Not decided on",
        "",
        *not_decided_on(results),
        "",
        "## Questions of `worker` that were not followed or were guessed",
        "",
        *disputed(results),
        "## The two wordings, without a summary, first repetition",
        "",
        *side_by_side(results),
        "## Answers that do not count",
        "",
        *left_out(results),
        "",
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
