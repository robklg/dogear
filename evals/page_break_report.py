"""The results of a run on page breaks as a Markdown page."""

from collections import Counter
from collections.abc import Iterator

from evals.page_break_decision import MOST_SECONDS, BreakStanding
from evals.page_breaks import CODE, BreakResults
from evals.report import table

LIMITS = (
    "Pages cut from texts are cleaner than pages read from photos, and a model wrote the texts. "
    "The rule asks the same of pages that a person photographed."
)


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.1f} %)" if whole else "0 of 0"


def stop(results: BreakResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Nothing is chosen."
    yield ""


def outcome(results: BreakResults) -> Iterator[str]:
    choice = results.choice()
    if choice is None:
        return

    def named(held: BreakStanding | None) -> str:
        return f"**{held.name}**" if held else "no check is good enough"

    yield f"- To withdraw a warning: {named(choice.withdrawing)}."
    yield f"- To raise a warning without page numbers: {named(choice.raising)}."
    yield ""


def checks(results: BreakResults) -> Iterator[str]:
    head = (
        "Check",
        "Next page: runs on",
        "Next page: does not (wrong)",
        "Left out: does not",
        "Left out: runs on (wrong)",
        "Median wait",
        "Cost of a break",
        "No answer",
    )
    rows = [
        (
            held.name,
            share(held.nexts_run_on, held.nexts),
            share(held.nexts_broken, held.nexts),
            share(held.gaps_broken, held.gaps),
            share(held.gaps_run_on, held.gaps),
            f"{held.seconds:.1f} s",
            f"${held.cost:.5f}",
            str(results.unanswered(held.name)),
        )
        for held in results.standings()
    ]
    yield from table(head, rows)


def wrong_answers(results: BreakResults) -> Iterator[str]:
    for name, held in results.checks.items():
        for one in held:
            if one.wrong and name != CODE.name:
                yield f"- {name}: {one.case.place}, {one.case.left_out} left out, {one.said}"


def render_breaks(results: BreakResults) -> str:
    lines = [
        "# Evaluation of page breaks",
        "",
        *stop(results),
        f"Cost: ${results.spent:.2f}.",
        f"A check with a median wait above {MOST_SECONDS:.0f} s takes no part.",
        "",
        *outcome(results),
        *checks(results),
        "",
        "## Wrong answers of the models",
        "",
        *(list(wrong_answers(results)) or ["None."]),
        "",
        "## Requests without an answer",
        "",
    ]
    counts = Counter((row.label, row.status) for row in results.failures)
    lines += [f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())]
    lines += ["" if counts else "None.", "", "## Limits", "", LIMITS]
    return "\n".join(lines) + "\n"
