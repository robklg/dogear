"""The results of a run on the second look as a Markdown page.

It holds counts, the names of the candidates and the numbers of the photos: no
word of a page, no title, no file name and no path (EVAL-004).
"""

from collections import Counter
from collections.abc import Iterator, Sequence

from dogear_worker.page_reading import SECOND_LOOK_SECONDS
from evals.report import table
from evals.second_look_decision import parts
from evals.second_looks import (
    CANDIDATES,
    CUT_KINDS,
    SIDES,
    WHOLE_KINDS,
    Candidate,
    Looked,
    SecondLookResults,
    Target,
    pages_of,
)

EDGES = ("cuts", "clear", "unsure")


def stop(results: SecondLookResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Nothing is chosen."
    yield ""


def outcome(results: SecondLookResults) -> Iterator[str]:
    if not results.complete:
        return
    chosen = results.choice()
    yield "## Outcome"
    yield ""
    yield "No candidate holds." if chosen is None else f"Chosen: **{chosen.name}**."
    yield ""


def judged(*, met: bool) -> str:
    return "met" if met else "not met"


def rule_rows(results: SecondLookResults) -> Iterator[Sequence[str]]:
    for candidate in CANDIDATES:
        held = results.standing(candidate)
        a, b, c, d = parts(held)
        median = "-" if held.median_ms is None else f"{held.median_ms} ms"
        lost = (
            f"{held.cut_called_whole} of {held.cut}, flagged "
            f"{held.flagged_cut_called_whole} of {held.flagged_cut}"
        )
        yield (
            candidate.name,
            f"{lost}: {judged(met=a)}",
            f"{held.flagged_whole_called_whole} of {held.flagged_whole}: {judged(met=b)}",
            f"{held.usable} of {held.asked}: {judged(met=c)}",
            f"{median}: {judged(met=d)}",
        )


def first_reading(results: SecondLookResults) -> Iterator[str]:
    # Every candidate has the same first reading of a target.
    held = {one.target.label: one for one in results.looks}.values()
    for name, cut in (("cut", True), ("whole", False)):
        of = [one for one in held if one.target.cut is cut]
        yield (
            f"- Of {len(of)} {name} targets it flagged {sum(one.first.flagged for one in of)}; "
            f"{sum(not one.first.found for one in of)} were not read."
        )
    unusable = sum(pages_of(row) is None for row in results.readings.values())
    yield f"- Readings without a usable answer: {unusable} of {len(results.readings)}."


def whole_of(looks: Sequence[Looked], *, flagged: bool) -> str:
    held = [one for one in looks if one.first.flagged is flagged]
    return f"{sum(one.called_whole for one in held)} of {len(held)}"


def called_rows(looks: Sequence[Looked]) -> Iterator[Sequence[str]]:
    kinds: list[tuple[str, str]] = [(kind, side) for kind in CUT_KINDS for side in SIDES]
    kinds += [(kind, "") for kind in WHOLE_KINDS]
    for kind, side in kinds:
        held = [
            one
            for one in looks
            # A region that ends at one side names it in its label alone.
            if one.target.kind == kind and (not one.target.cut or one.target.side == side)
        ]
        if held:
            truth = "cut" if held[0].target.cut else "whole"
            yield (
                truth,
                f"{kind} {side}".strip(),
                whole_of(held, flagged=True),
                whole_of(held, flagged=False),
            )


def edge_rows(looks: Sequence[Looked]) -> Iterator[Sequence[str]]:
    for side in SIDES:
        said = Counter(getattr(one.look, side) for one in looks if one.look)
        yield (side, *(str(said[edge]) for edge in EDGES))


def waited(seconds: float | None) -> str:
    return "-" if seconds is None else f"{seconds:.1f} s"


def waits(results: SecondLookResults, candidate: Candidate) -> str:
    seconds = [one.row.seconds for one in results.usable(candidate)]
    slow, taken = results.slow(candidate)
    return (
        f"- Median wait {waited(results.median(candidate))}, median wait on whole photos "
        f"{waited(results.median(candidate, 'photo'))}, slowest "
        f"{waited(max(seconds, default=None))}. Usable answers slower than the worker waits "
        f"({SECOND_LOOK_SECONDS:.0f} s): {slow}, of them {taken} flagged whole pages called "
        "whole."
    )


def candidate_part(results: SecondLookResults, candidate: Candidate) -> Iterator[str]:
    looks = results.usable(candidate)
    yield f"## {candidate.name}"
    yield ""
    yield waits(results, candidate)
    yield f"- Cost: ${results.standing(candidate).cost:.4f}."
    yield ""
    yield from table(
        ("Truth", "Picture", "Called whole, flagged", "Called whole, not flagged"),
        list(called_rows(looks)),
    )
    yield ""
    yield from table(("Edge", *EDGES), list(edge_rows(looks)))
    yield ""


def unanswered(results: SecondLookResults) -> Iterator[str]:
    counts: list[tuple[Target, str]] = [
        (one.target, f"{one.candidate.name}: {one.status}") for one in results.looks if not one.look
    ]
    for target, said in counts:
        yield f"- {target.label}, {said}"
    if counts:
        yield ""
        yield "A run that continues (`RUN=<name>`) asks again where no answer came."
    else:
        yield "None."


def render_second_looks(results: SecondLookResults) -> str:
    targets = results.targets
    cut = sum(one.cut for one in targets)
    photos = len({one.photo for one in targets})
    counted = f"{cut} cut and {len(targets) - cut} whole"
    lines = [
        "# Evaluation of the second look",
        "",
        f"Photos: {photos}. Targets: {len(targets)}, {counted}. Each is asked once.",
        "",
        *stop(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *outcome(results),
        "## The rule",
        "",
        *table(
            (
                "Candidate",
                "(a) cut pages called whole",
                "(b) flagged whole pages called whole",
                "(c) usable answers",
                "(d) median wait",
            ),
            list(rule_rows(results)),
        ),
        "",
        "## The first reading",
        "",
        *first_reading(results),
        "",
        *(line for one in CANDIDATES for line in candidate_part(results, one)),
        "## Requests without a usable answer",
        "",
        *unanswered(results),
    ]
    return "\n".join(lines) + "\n"
