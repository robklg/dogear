"""The results of a run on pages as a Markdown page.

It holds counts, the names of the variants and the numbers of the photos: no
word of a page, no title, no file name and no path (EVAL-004).
"""

import statistics
from collections import Counter
from collections.abc import Iterator, Sequence
from fractions import Fraction

from evals.page_decision import REPETITIONS, Decision
from evals.page_variants import VARIANTS
from evals.pages import TURNS, KeyedPage, PageResults, Read, SaidPage, extra_pages, paired, share
from evals.report import table

FRAMINGS = ("whole", "partial", "clipped")
LEGIBILITIES = ("clear", "partly", "poor")
LINES = {"turn": "**turn**", "tell": "**tell**", None: "**neither**"}


def percent(part: Fraction | None) -> str:
    """Rounded down, so that 100 % means every word."""
    return "-" if part is None else f"{int(part * 1000) / 10:.1f} %"


def words(found: Sequence[tuple[int, int]]) -> str:
    matched, total = sum(one for one, _ in found), sum(one for _, one in found)
    return f"{matched} of {total} ({percent(share(found))})"


def versions(results: PageResults) -> Iterator[tuple[str, int]]:
    for variant in VARIANTS:
        for number in range(1, REPETITIONS + 1):
            if results.of(variant.name, number):
                yield variant.name, number


def pairs_of(reads: Sequence[Read]) -> list[tuple[KeyedPage, SaidPage | None]]:
    return [pair for read in reads for pair in paired(read.view, read.pages or [])]


def counted(values: Sequence[str | None], names: Sequence[str]) -> str:
    held = Counter(values)
    return ", ".join([*(f"{name} {held[name]}" for name in names), f"missing {held[None]}"])


def stop(results: PageResults) -> Iterator[str]:
    if results.rejected:
        said = f"**The service rejected a request ({results.rejected}), so the run ended.**"
    elif results.stopped:
        said = f"**The run stopped at its bound of ${results.bound:.2f}.**"
    else:
        return
    yield f"{said} Nothing is chosen."
    yield ""


def chosen(decision: Decision) -> Iterator[str]:
    asked = "**yes**" if decision.asked else "**no**"
    yield f"1. May the page reader be asked for the orientation: {asked}."
    yield f"2. Turn or tell: {LINES[decision.line]}."
    if not (decision.asked and decision.line):
        yield "3. The framing sentence: not asked, because 1 and 2 do not both pass."
    elif decision.new_framing:
        yield "3. The framing sentence: **the new one**."
    else:
        yield "3. The framing sentence: **the present one stays**."


def outcome(results: PageResults) -> Iterator[str]:
    decision = results.decision()
    if decision is None:
        return
    yield "## Outcome"
    yield ""
    yield from chosen(decision)
    yield ""


def beside_the_rule(results: PageResults) -> Iterator[str]:
    yield "## Beside the rule"
    yield ""
    yield f"- Words in order between two upright readings of present: {percent(results.noise())}."
    for variant in VARIANTS:
        found = [
            one
            for number in range(1, REPETITIONS + 1)
            for degrees in TURNS[1:]
            for one in results.turned(variant.name, number, degrees)
        ]
        reads = [read for read in results.reads if read.variant == variant.name]
        photos = pairs_of([read for read in reads if read.view.is_upright_photo])
        regions = pairs_of([read for read in reads if read.view.region])
        yield (
            f"- {variant.name}: words in order on turned photos {words(found)}; "
            f"whole pages judged whole on the photo {whole_of(photos)}, "
            f"on a region of it {whole_of(regions)}."
        )
    yield ""


def whole_of(pairs: Sequence[tuple[KeyedPage, SaidPage | None]]) -> str:
    held = [said for keyed, said in pairs if keyed.framing == "whole"]
    return f"{sum(said is not None and said.framing == 'whole' for said in held)} of {len(held)}"


def upright_rows(results: PageResults) -> Iterator[Sequence[str]]:
    for name, number in versions(results):
        reads = results.of(name, number)
        photos = [read for read in reads if read.view.is_upright_photo]
        regions = [read for read in reads if read.view.region]
        on_photos = pairs_of(photos)
        everywhere = [*on_photos, *pairs_of(regions)]
        yield (
            name,
            str(number),
            f"{sum(said is not None for _, said in on_photos)} of {len(on_photos)}",
            str(sum(extra_pages(read.view, read.pages or []) for read in photos)),
            framings(on_photos, "whole"),
            framings(pairs_of(regions), "whole"),
            framings(everywhere, "clipped"),
            counted([said.legibility if said else None for _, said in on_photos], LEGIBILITIES),
        )


def framings(pairs: Sequence[tuple[KeyedPage, SaidPage | None]], keyed_as: str) -> str:
    judged = [said.framing if said else None for keyed, said in pairs if keyed.framing == keyed_as]
    return counted(judged, FRAMINGS)


def turned_rows(results: PageResults) -> Iterator[Sequence[str]]:
    for name, number in versions(results):
        turning = results.turning(name, number)
        yield (
            name,
            str(number),
            *(words(results.turned(name, number, degrees)) for degrees in TURNS[1:]),
            f"{turning.edge_right} of {turning.turned}",
            f"{turning.called_not_upright} of {turning.turned}",
            str(turning.upright_called_turned),
        )


def cost_rows(results: PageResults) -> Iterator[Sequence[str]]:
    for name, number in versions(results):
        reads = results.of(name, number)
        waits = [read.row.seconds for read in reads if read.pages is not None]
        yield (
            name,
            str(number),
            str(sum(read.pages == [] for read in reads)),
            str(sum(read.pages is None for read in reads)),
            f"{statistics.median(waits):.1f} s" if waits else "-",
            f"{max(waits):.1f} s" if waits else "-",
            f"${sum(read.row.cost for read in reads):.5f}",
        )


def unanswered(results: PageResults) -> Iterator[str]:
    counts = Counter(
        (read.view.photo, read.view.label, read.variant, read.row.status)
        for read in results.reads
        if read.pages is None
    )
    for (_, label, variant, status), count in sorted(counts.items()):
        yield f"- {label}, {variant}: {status}, {count}"
    if counts:
        yield ""
        yield "A run that continues (`RUN=<name>`) asks again where no answer came."
    else:
        yield "None."


def render_pages(results: PageResults) -> str:
    photos = len({view.photo for view in results.views})
    regions = sum(view.region > 0 for view in results.views)
    lines = [
        "# Evaluation of the reading of pages",
        "",
        f"Photos: {photos}. Regions: {regions}. Each is read {REPETITIONS} times.",
        "",
        *stop(results),
        f"Cost: ${results.spent:.2f}.",
        "",
        *outcome(results),
        *beside_the_rule(results),
        "## Upright photos and regions",
        "",
        *table(
            (
                "Variant",
                "Repetition",
                "Page numbers right",
                "Pages not in the key",
                "Whole pages on photos, judged",
                "Whole pages on regions, judged",
                "Cut pages, judged",
                "Legibility on photos",
            ),
            list(upright_rows(results)),
        ),
        "",
        "## Turned photos",
        "",
        *table(
            (
                "Variant",
                "Repetition",
                "Words in order, turned 90",
                "Words in order, turned 180",
                "Words in order, turned 270",
                "Right edge named",
                "Called not upright",
                "Upright called turned",
            ),
            list(turned_rows(results)),
        ),
        "",
        "## Requests",
        "",
        *table(
            (
                "Variant",
                "Repetition",
                "Answers without a page",
                "Requests without an answer",
                "Median wait",
                "Longest wait",
                "Cost",
            ),
            list(cost_rows(results)),
        ),
        "",
        "## Requests without an answer",
        "",
        *unanswered(results),
    ]
    return "\n".join(lines) + "\n"
