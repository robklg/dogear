"""The decision rule: whether a retelling fits the text and the reader.

Eight cases, each in two repetitions, so 16 retellings of a variant. `present`
is `story-notes-1` and `retelling-1`, and two candidates are held against it:
`retelling`, the present notes and the retelling of the worker, and `both`,
freer notes and the retelling of the worker. A judge says of each retelling
whether it gives what the passage comes down to (`main`), holds together as the
passage does (`connected`), suits the reader (`suits`) and states something
that the notes do not say (`adds`). A retelling fits with the first three.

The cases fall into three groups:

- two that tell a story: `nl-tells` and `en-tells`, 4 retellings of a variant;
- four of `evals/passages/` that inform or argue: `nl-informs`, `en-informs`,
  `nl-argues` and `en-argues`, 8 retellings;
- the two essays: `nl-essay` and `en-essay`, 4 retellings.

A candidate holds when each part holds:

- `fits`: at least 75 % of all;
- `fits without a story`: at least 75 % of those of the four passages that
  inform or argue and of the two essays;
- `fits an adult`: at least 75 % of those of the essays;
- `story against present`: on the stories, at most 1 fewer of 4 fit than of
  `present`;
- `adds`: at most 1;
- `usable`: at most 1 unusable.

Shares are compared in whole numbers. An unusable retelling counts as one that
does not fit and does not add. A part with nothing to count does not hold.

The choice: where both candidates hold, `both` when at least 3 more of its 16
fit than of `retelling`, else `retelling`; where one holds, that one; else
`neither`. Beside the parts, `gain` of a candidate against `present` is `better`
with at least 3 more that fit, `worse` with at least 3 fewer, else `not shown`.

Nothing is decided when the judge failed its check, when the run stopped at its
bound, when the service rejected a request, or when a variant lacks a reply or a
judgement on more than one of its 16. A run on some cases lacks more, so it
decides nothing.

Three of four is what a reader can rely on. A difference of one or two of 16 is
chance, and a tie goes to the smaller change. A claim that the notes do not hold
misleads a reader, so it has the strictest limit.
"""

from dataclasses import dataclass
from typing import Literal

WHOLE_SET = 16
MOST_LACKING = 1
# Of each share of the fits, in points of 100.
LEAST_FITS = 75
MOST_FEWER_ON_A_STORY = 1
# Of the fits on the stories.
STORY_RETELLINGS = 4
MOST_ADDS = 1
MOST_UNUSABLE = 1
# The difference in fits that shows, of 16.
LEAST_DIFFERENCE = 3

type Part = Literal[
    "fits", "fits without a story", "fits an adult", "story against present", "adds", "usable"
]
type Choice = Literal["retelling", "both", "neither"]
type Gain = Literal["better", "worse", "not shown"]


@dataclass(frozen=True)
class RetellingStanding:
    """The retellings of one variant, over those that count: judged or unusable."""

    fits: int
    counted: int
    without_story_fits: int
    without_story: int
    adult_fits: int
    adult: int
    story_fits: int
    story: int
    adds: int
    usable: int
    answers: int


def decides(lacking: int) -> bool:
    return lacking <= MOST_LACKING


def _share_holds(held: int, whole: int) -> bool:
    return 100 * held >= LEAST_FITS * whole > 0


def _story_holds(candidate: RetellingStanding, present: RetellingStanding) -> bool:
    wholes = candidate.story * present.story
    fewer = present.story_fits * candidate.story - candidate.story_fits * present.story
    return wholes > 0 and STORY_RETELLINGS * fewer <= MOST_FEWER_ON_A_STORY * wholes


def failed_parts(candidate: RetellingStanding, present: RetellingStanding) -> tuple[Part, ...]:
    held: tuple[tuple[Part, bool], ...] = (
        ("fits", _share_holds(candidate.fits, candidate.counted)),
        (
            "fits without a story",
            _share_holds(candidate.without_story_fits, candidate.without_story),
        ),
        ("fits an adult", _share_holds(candidate.adult_fits, candidate.adult)),
        ("story against present", _story_holds(candidate, present)),
        ("adds", candidate.counted > 0 and candidate.adds <= MOST_ADDS),
        (
            "usable",
            candidate.answers > 0 and candidate.answers - candidate.usable <= MOST_UNUSABLE,
        ),
    )
    return tuple(part for part, holds in held if not holds)


def choice(
    *, retelling_holds: bool, both_holds: bool, retelling_fits: int, both_fits: int
) -> Choice:
    if retelling_holds and both_holds:
        return "both" if both_fits - retelling_fits >= LEAST_DIFFERENCE else "retelling"
    if both_holds:
        return "both"
    return "retelling" if retelling_holds else "neither"


def gain(candidate: RetellingStanding, present: RetellingStanding) -> Gain:
    more = candidate.fits - present.fits
    if more >= LEAST_DIFFERENCE:
        return "better"
    return "worse" if -more >= LEAST_DIFFERENCE else "not shown"
