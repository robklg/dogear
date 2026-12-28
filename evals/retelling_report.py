"""The results of a run on retellings as a Markdown page.

The passages are invented, so the page shows the retellings.
"""

import statistics
from collections import Counter
from collections.abc import Callable, Iterator, Sequence

from dogear_domain.accounts import TIERS
from evals.basic_questions import TEXT_KINDS
from evals.report import table
from evals.retelling_decision import (
    LEAST_FITS,
    MOST_ADDS,
    MOST_FEWER_ON_A_STORY,
    MOST_LACKING,
    MOST_UNUSABLE,
    WHOLE_SET,
    Part,
    RetellingStanding,
    decides,
    gain,
)
from evals.retelling_variants import CANDIDATE_VERSION, VARIANTS, WORDINGS, Variant
from evals.retellings import (
    ANSWERS,
    Noted,
    RetellingResults,
    Retold,
    State,
    judge_passes,
)

CANDIDATES: tuple[Variant, ...] = ("retelling", "both")
MOST_WORDS = 120
PARTS: dict[Part, str] = {
    "fits": f"{LEAST_FITS} % or more",
    "fits without a story": f"{LEAST_FITS} % or more",
    "fits an adult": f"{LEAST_FITS} % or more",
    "story against present": f"at most {MOST_FEWER_ON_A_STORY} fewer of 4",
    "adds": f"at most {MOST_ADDS}",
    "usable": f"at most {MOST_UNUSABLE} unusable",
}
LIMITS = (
    "The passages are short and invented. A model judges a model. A gist is one person's choice "
    "of what a reader remembers. No earlier notes are asked. The app language is that of the "
    "book. Each request is sent once, without the second attempt of the worker."
)


def stop(results: RetellingResults) -> Iterator[str]:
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


def judge_check(results: RetellingResults) -> Iterator[str]:
    held = results.check
    right = ", ".join(f"{name} {count}" for name, count in zip(ANSWERS, held.right, strict=True))
    said = "passes" if judge_passes(held) else "fails"
    yield (
        f"The judge {said} its check on {held.pairs} pairs (at least 9 of 10 right for each "
        f"answer): {right}. No answer on {held.unanswered}."
    )


def counted(standing: RetellingStanding, part: Part) -> str:
    return {
        "fits": f"{standing.fits} of {standing.counted}",
        "fits without a story": f"{standing.without_story_fits} of {standing.without_story}",
        "fits an adult": f"{standing.adult_fits} of {standing.adult}",
        "story against present": f"{standing.story_fits} of {standing.story}",
        "adds": f"{standing.adds} of {standing.counted}",
        "usable": f"{standing.usable} of {standing.answers}",
    }[part]


def figures(results: RetellingResults) -> Iterator[str]:
    head = ("Part", "Limit", "`present`", "`retelling`", "`both`")
    rows = [
        (part, limit, *(counted(results.standing(variant), part) for variant in VARIANTS))
        for part, limit in PARTS.items()
    ]
    yield from table(head, rows)


def outcome(results: RetellingResults) -> Iterator[str]:
    chosen = results.decision()
    if chosen is None:
        yield "Nothing is decided."
        if not judge_passes(results.check):
            yield "The judge did not pass its check."
            return
        for variant in VARIANTS:
            if not decides(results.lacking(variant)):
                yield (
                    f"`{variant}`: {results.lacking(variant)} of its {WHOLE_SET} retellings lack "
                    f"a reply or a judgement, more than {MOST_LACKING}."
                )
        return
    yield f"**The choice: `{chosen}`.**"
    yield ""
    present = results.standing("present")
    for candidate in CANDIDATES:
        failed = results.failed(candidate)
        said = f"fails {', '.join(failed)}" if failed else "holds"
        yield (
            f"- `{candidate}` {said}; gain against `present`: "
            f"{gain(results.standing(candidate), present)}."
        )


type Picked = Callable[[Retold], bool]


def answers_by_group(results: RetellingResults) -> Iterator[str]:
    groups: list[tuple[str, Picked]] = [
        ("all", lambda _: True),
        *(
            (f"text that {kind}", lambda one, kind=kind: one.case.text == kind)
            for kind in TEXT_KINDS
        ),
        ("essays", lambda one: one.case.adult),
        *((tier, lambda one, tier=tier: one.case.tier == tier) for tier in TIERS),
    ]
    head = ("Retellings", "Variant", *ANSWERS, "judged")
    rows: list[tuple[str, ...]] = []
    for name, picked in groups:
        for variant in VARIANTS:
            held = [one.judgement for one in results.of(variant) if picked(one)]
            judged = [one for one in held if one is not None]
            rows.append(
                (
                    name,
                    f"`{variant}`",
                    *(str(sum(getattr(one, answer) for one in judged)) for answer in ANSWERS),
                    str(len(judged)),
                )
            )
    yield from table(head, rows)


def notes_and_lengths(results: RetellingResults) -> Iterator[str]:
    for wording in WORDINGS:
        held: list[Noted] = [
            noted for (_, each, _), noted in results.notes.items() if each == wording
        ]
        notes = [noted.notes for noted in held if noted.notes is not None]
        yield (
            f"- Notes `{wording}`: {sum(len(one.events) for one in notes)} events, "
            f"{sum(len(one.characters) for one in notes)} characters, "
            f"{sum(len(one.open_questions) for one in notes)} open questions; "
            f"{sum(noted.left_out for noted in held)} events and characters left out for want of "
            "a quote."
        )
    for variant in VARIANTS:
        lengths = [len(one.text.split()) for one in results.of(variant) if one.text]
        if lengths:
            yield (
                f"- Retellings `{variant}`: median {statistics.median(lengths):.0f} words; "
                f"{sum(length > MOST_WORDS for length in lengths)} have more than {MOST_WORDS}."
            )


def shown(held: Retold) -> Iterator[str]:
    yield f"**{held.variant}**"
    yield ""
    if held.judgement is None:
        yield held.text or "No retelling."
        yield ""
        yield f"{held.state}{f': {held.reason}' if held.reason else ''}."
    else:
        yield held.text
        yield ""
        said = ", ".join(
            f"{name} {'yes' if getattr(held.judgement, name) else 'no'}" for name in ANSWERS
        )
        yield f"{said}. {held.judgement.because}"
    yield ""


def side_by_side(results: RetellingResults) -> Iterator[str]:
    """The three retellings of each case and repetition, for a person to judge."""
    for case in results.cases:
        yield f"### {case.name}"
        yield ""
        for repetition in sorted({one.repetition for one in results.retold}):
            yield f"#### Repetition {repetition}"
            yield ""
            for held in results.retold:
                if held.case.name == case.name and held.repetition == repetition:
                    yield from shown(held)


def left_out(results: RetellingResults) -> Iterator[str]:
    states: tuple[tuple[State, str], ...] = (
        ("unanswered", "Without a reply"),
        ("unjudged", "Without a judgement"),
        ("unusable", "Not usable"),
    )
    for state, name in states:
        counts = ", ".join(f"`{one}` {results.count(state, one)}" for one in VARIANTS)
        yield f"{name}: {counts}."
    reasons = Counter(
        (one.variant, one.case.name, one.reason) for one in results.retold if one.reason
    )
    for (variant, name, reason), count in sorted(reasons.items()):
        yield f"- {variant}, {name}: {reason}, {count}"


def cost_and_waits(results: RetellingResults) -> Iterator[str]:
    steps: dict[str, list[tuple[float, float]]] = {}
    for step, row in results.rows:
        steps.setdefault(step, []).append((row.cost, row.seconds))
    for step, held in steps.items():
        waits: Sequence[float] = [seconds for _, seconds in held]
        yield (
            f"- {step}: ${sum(cost for cost, _ in held):.2f}, wait median "
            f"{statistics.median(waits):.0f} s, slowest {max(waits):.0f} s."
        )


def render_retellings(results: RetellingResults) -> str:
    counts = Counter((row.label, row.status) for row in results.failures)
    failures = [
        f"- {label}: {status}, {count}" for (label, status), count in sorted(counts.items())
    ]
    lines = [
        "# Evaluation of retellings",
        "",
        *stop(results),
        *judge_check(results),
        f"Version of the candidates: `{CANDIDATE_VERSION}`. Cost: ${results.spent:.2f}.",
        "",
        *figures(results),
        "",
        *outcome(results),
        "",
        "## The answers apart",
        "",
        *answers_by_group(results),
        "",
        "## Notes and lengths",
        "",
        *notes_and_lengths(results),
        "",
        "## Retellings side by side",
        "",
        *side_by_side(results),
        "## Retellings that do not count",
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
