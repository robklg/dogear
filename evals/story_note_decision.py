"""The decision rule: whether the check of a summary finds as much with changed story notes.

`SET=story-notes` asks `stories/` with the memory "story notes, sonnet" alone,
with the worker's instructions for the notes. The notes hold when

- at least 7 of the 9 faults are found: the 70 % of the rule of `stories/`, and
  the tie of one below the 8 that `memory-1` measured; and
- at most one faultless summary is called wrong, as in that rule.

Nothing is decided when the judge fails its check, with fewer than two complete
repetitions, when a case has too few answers, when the run stopped at its
bound, or when the service rejected a request. A run on some stories lacks
cases, so it decides nothing.
"""

from dataclasses import dataclass

from evals.decision import REPETITIONS_NEEDED

# The cases of the three stories, five summaries each, and those with a fault.
CASES = 15
FAULTS = 9
LEAST_FOUND = 7
MOST_ACCUSED = 1


@dataclass(frozen=True)
class NotesStanding:
    found: int
    faults: int
    # The summaries without a fault that were called wrong.
    accused: int


def decides(*, repetitions: int, answered: int) -> bool:
    """`answered` is the number of cases with enough answers."""
    return repetitions >= REPETITIONS_NEEDED and answered == CASES


def holds(standing: NotesStanding) -> bool:
    return (
        standing.faults == FAULTS
        and standing.found >= LEAST_FOUND
        and standing.accused <= MOST_ACCUSED
    )
