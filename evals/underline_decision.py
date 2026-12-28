"""The decision rule for the search for underlines on a photo.

A model is asked for the underlined words of each photo of a key. The key names,
for each photo, the underlined entries and those whose line is faint.

- Words are compared by `quoted_words` of `dogear_domain.reading`, as the core
  server compares them: case, punctuation and a hyphen at the end of a line
  change nothing.
- An entry of the key is found when one find has exactly its words, or when each
  of its words is a find by itself. Found words are counted, not entries.
- A find that is no entry, no word of an entry of several words and no faint
  entry is a false find. A find with more words than its entry is a false find
  and finds nothing: the app would select the wrong words. A find that is said
  twice of one photo counts once.
- Faint entries are counted apart. A miss of one fails nothing, and finding one
  is no false find.

A model passes when **in each of the three repetitions** it finds at least 80 %
of the words to find, makes at most one false find over all photos and none on a
photo without a mark, answers every photo, and takes at most `MOST_SECONDS` for
its slowest answer: the worker ends the request then, and the underlines of
that photo are lost.

Of the models that pass, the cheaper one wins. When none passes,
`FIND_UNDERLINES` stays off.

A second rule, `joins_lines`, says whether a model reads a line that goes on
under the next line of print as one entry. The key names the entries that go on
over a line end. Of those of the three repetitions together, on the answered
photos, at least 80 % come back as one entry with exactly their words. Without
such an entry nothing is decided about it.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from dogear_worker.underlines import TIME_LIMIT_SECONDS

REPETITIONS = 3
MOST_FALSE_FINDS = 1
# The worker is the first to stop waiting, before the core server.
MOST_SECONDS = TIME_LIMIT_SECONDS


@dataclass(frozen=True)
class Repetition:
    """What a model found in one pass over all photos."""

    number: int
    # The words of the answered photos: those to find, and the faint ones apart.
    to_find: int
    found: int
    faint: int
    faint_found: int
    false_finds: int
    # The false finds on photos without a mark.
    false_on_unmarked: int
    # The photos without a usable answer.
    unanswered: int
    # The waits for the answered photos.
    median_seconds: float
    longest_seconds: float
    # Dollars, for all photos.
    cost: float
    # The entries over a line end of the answered photos, and those that came back as one.
    over_line_end: int = 0
    joined: int = 0

    @property
    def missed(self) -> int:
        return self.to_find - self.found


@dataclass(frozen=True)
class UnderlineStanding:
    model: str
    repetitions: tuple[Repetition, ...]
    # The mean cost in dollars of one photo.
    cost: float


def passes_once(held: Repetition) -> bool:
    return (
        held.unanswered == 0
        and held.to_find > 0
        # At least 80 %.
        and 5 * held.found >= 4 * held.to_find
        and held.false_finds <= MOST_FALSE_FINDS
        and held.false_on_unmarked == 0
        and held.longest_seconds <= MOST_SECONDS
    )


def passes(held: UnderlineStanding) -> bool:
    return len(held.repetitions) == REPETITIONS and all(map(passes_once, held.repetitions))


def joins_lines(held: UnderlineStanding) -> bool | None:
    """Whether the second rule holds, or None where nothing is decided about it."""
    total = sum(one.over_line_end for one in held.repetitions)
    if len(held.repetitions) != REPETITIONS or not total:
        return None
    # At least 80 %.
    return 5 * sum(one.joined for one in held.repetitions) >= 4 * total


def choose(standings: Sequence[UnderlineStanding]) -> UnderlineStanding | None:
    """The cheapest model that passes, or None where none does."""
    return min(filter(passes, standings), key=lambda held: held.cost, default=None)
