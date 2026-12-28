"""The results of a run on underlines as a Markdown page.

It holds counts, the names of the models and the numbers of the photos: no word
of a page, no title, no file name and no path (EVAL-004).
"""

from collections import Counter
from collections.abc import Iterator

from dogear_worker.underline_instructions import DEFAULT_MODEL
from evals.report import table
from evals.underline_decision import MOST_SECONDS, passes
from evals.underlines import UnderlineResults

NUMBERS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")


def limits(photos: int) -> str:
    number = NUMBERS[photos] if photos < len(NUMBERS) else str(photos)
    shows = "photo shows" if photos == 1 else "photos show"
    return f"{number} {shows} whether this works at all, and not how often it works."


def stop(results: UnderlineResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Nothing is chosen."
    yield ""


def outcome(results: UnderlineResults) -> Iterator[str]:
    if results.stopped:
        return
    passing = [held.model for held in results.standings() if passes(held)]
    chosen = results.choice()
    yield "## Outcome"
    yield ""
    if chosen:
        yield f"- Passing: {', '.join(passing)}."
        yield f"- Chosen: **{chosen.model}**, at ${chosen.cost:.5f} a photo."
    else:
        yield "- No model passes, so `FIND_UNDERLINES` stays off."
    yield ""
    yield from over_line_end(results)
    yield ""


def over_line_end(results: UnderlineResults) -> Iterator[str]:
    """The outcome of the second rule, which chooses no model."""
    held = results.joins()
    if held is None:
        yield (
            "Lines that go on: nothing is decided about lines that go on, because no answered "
            "photo of the worker's model holds an entry over a line end in every repetition."
        )
        return
    (standing,) = (one for one in results.standings() if one.model == DEFAULT_MODEL)
    joined = sum(one.joined for one in standing.repetitions)
    total = sum(one.over_line_end for one in standing.repetitions)
    said = "passes" if held else "fails"
    yield (
        f"Lines that go on: {DEFAULT_MODEL} brought back {joined} of {total} as one entry: "
        f"{said} (at least 80 %)."
    )


def repetitions(results: UnderlineResults) -> Iterator[str]:
    head = (
        "Model",
        "Repetition",
        "Words found",
        "Words missed",
        "Faint words found",
        "Over a line end, joined",
        "False finds",
        "False finds without a mark",
        "Photos without an answer",
        "Median wait",
        "Longest wait",
        "Cost",
    )
    rows = [
        (
            held.model,
            str(one.number),
            f"{one.found} of {one.to_find}",
            str(one.missed),
            f"{one.faint_found} of {one.faint}",
            f"{one.joined} of {one.over_line_end}",
            str(one.false_finds),
            str(one.false_on_unmarked),
            str(one.unanswered),
            f"{one.median_seconds:.1f} s",
            f"{one.longest_seconds:.1f} s",
            f"${one.cost:.5f}",
        )
        for held in results.standings()
        for one in held.repetitions
    ]
    yield from table(head, rows)


def unanswered(results: UnderlineResults) -> Iterator[str]:
    counts = Counter(
        (read.photo.number, read.model, read.row.status)
        for read in results.reads
        if read.row.status != "ok"
    )
    for (number, model, status), count in sorted(counts.items()):
        yield f"- photo {number}, {model}: {status}, {count}"
    if counts:
        yield ""
        yield "A run that continues (`RUN=<name>`) asks again where no answer came."
    else:
        yield "None."


def render_underlines(results: UnderlineResults) -> str:
    lines = [
        "# Evaluation of underlines",
        "",
        limits(results.photos),
        "",
        *stop(results),
        f"Cost: ${results.spent:.2f}.",
        f"An answer that takes more than {MOST_SECONDS:.0f} s fails its repetition.",
        "",
        *outcome(results),
        *repetitions(results),
        "",
        "## Requests without an answer",
        "",
        *unanswered(results),
    ]
    return "\n".join(lines) + "\n"
