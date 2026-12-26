"""The results of a run on the questions as a Markdown page."""

import statistics
from collections import Counter
from collections.abc import Iterator

from evals.models import JUDGE
from evals.question_decision import MOST_LACKING, WHOLE_SET, Part, QuestionStanding, decides
from evals.question_instructions import LETTERS
from evals.questions import Dispute, Results

PARTS: dict[Part, tuple[str, int]] = {
    "basic": ("basic questions judged basic", 90),
    "inferential": ("inferential questions judged inferential", 80),
    "one right": ("the marked option is the only one judged right", 95),
    "usable": ("usable answers", 90),
}
LIMITS = (
    "A model judges the questions of a model, on seven passages that are easier to read than "
    "many books. Each request is sent once, without the second attempt of the worker."
)


def stop(results: Results) -> Iterator[str]:
    if results.rejected:
        said = f"The service rejected a request ({results.rejected}), so the run ended."
    elif results.stopped:
        said = f"The run stopped at its bound of ${results.bound:.2f}."
    else:
        return
    yield f"**{said}**"
    yield ""


def judge_check(results: Results) -> Iterator[str]:
    held = results.checked
    yield (
        f"The judge named the right options on {held.right_options} of {held.total} questions "
        f"of its check, and the kind on {held.right_kinds} of {held.total}."
    )
    if held.unanswered:
        yield (
            f"It gave no judgement on {held.unanswered} passages of the check; a run with the "
            "same name asks again."
        )


def counted(standing: QuestionStanding, part: Part) -> tuple[int, int]:
    return {
        "basic": (standing.judged_basic, standing.basic),
        "inferential": (standing.judged_inferential, standing.inferential),
        "one right": (standing.one_right, standing.questions),
        "usable": (standing.usable, standing.answers),
    }[part]


def outcome(results: Results) -> Iterator[str]:
    standing = results.standing()
    for part, (name, least) in PARTS.items():
        held, whole = counted(standing, part)
        yield f"- {name}: {held} of {whole}, at least {least} %"
    yield ""
    failed = results.decision()
    if failed is None:
        yield "Nothing is decided."
        if not results.checked.passes:
            yield "The judge did not pass its check."
        elif not decides(standing):
            yield (
                f"{standing.lacking} of the {WHOLE_SET} requests lack an answer or a "
                f"judgement, more than {MOST_LACKING}."
            )
        return
    if not failed:
        yield "**The rubric writes a question of a stated kind.**"
        return
    yield "**The rubric does not write a question of a stated kind.**"
    yield ""
    for part in failed:
        yield f"Fails: {PARTS[part][0]}."


def left_out(results: Results) -> Iterator[str]:
    yield f"Without an answer: {results.count('unanswered')}."
    yield f"Without a judgement: {results.count('unjudged')}."
    yield f"Not usable: {results.count('unusable')}."
    for one in results.outcomes:
        if one.state == "unusable":
            yield f"- {one.case.name}, {one.case.tier}: {one.reason}"


def dispute(held: Dispute) -> Iterator[str]:
    question, judged = held.shown.question, held.judged
    yield f"### {held.case.name}, {held.case.tier}, written as {held.shown.kind}"
    yield ""
    yield question.text
    yield ""
    options = zip(LETTERS, question.options, strict=True)
    yield from (f"- {letter}) {option}" for letter, option in options)
    yield ""
    yield f"Marked: {held.marked}. Quote: {question.quote}"
    yield f"Judged: {judged.kind}, right: {', '.join(judged.right) or 'none'}"
    yield ""


def also_seen(results: Results) -> Iterator[str]:
    """Figures that the rule does not decide on."""
    # The request with the complete summary is the one for the second tier.
    named = sum(o.misunderstandings for o in results.outcomes if o.case.tier == "explorer")
    yield f"- Misunderstandings named in complete summaries: {named}."
    unquoted = sum(one.unquoted for one in results.outcomes)
    yield f"- Findings without a quote that is in the passage: {unquoted}."
    rows = results.answers
    yield (
        f"- Tokens of the answers: {sum(row.input_tokens for row in rows)} in, "
        f"{sum(row.output_tokens for row in rows)} out."
    )
    if rows:
        waits = [row.seconds for row in rows]
        median, slowest = statistics.median(waits), max(waits)
        yield f"- Wait for an answer: median {median:.0f} s, slowest {slowest:.0f} s."
    answers = sum(row.cost for row in rows)
    judge = results.spent - answers
    yield f"- Cost of the answers: ${answers:.2f}; of the judge ({JUDGE}): ${judge:.2f}."


def render_questions(results: Results) -> str:
    disputes = [line for held in results.disputes() for line in dispute(held)]
    lines = [
        "# Evaluation of the questions",
        "",
        *stop(results),
        *judge_check(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *outcome(results),
        "",
        "## Requests that do not count",
        "",
        *left_out(results),
        "",
        "## Disputed questions",
        "",
        *(disputes or ["None.", ""]),
        "## Not decided on",
        "",
        *also_seen(results),
        "",
        "## Requests without an answer",
        "",
    ]
    counts = Counter((row.label, row.status) for row in results.failures)
    lines += [f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())]
    lines += ["" if counts else "None.", "", "## Limits", "", LIMITS]
    return "\n".join(lines) + "\n"
