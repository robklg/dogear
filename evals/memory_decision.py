"""The decision rule for the memory of a story, as `CLAUDE.md` states it."""

from collections.abc import Sequence
from dataclasses import dataclass

# The faults that "none" has to find fewer than the best memory.
FEWER_WITHOUT = 2
MOST_ACCUSED = 1


@dataclass(frozen=True)
class MemoryStanding:
    """What a check did with one memory of the earlier reading sessions, in cases."""

    name: str
    found: int
    faults: int
    # The summaries without a fault that were called wrong.
    accused: int
    # The supported questions about a reason, a feeling or a link.
    deep: int
    # Dollars for one reading session at the end of a long book.
    cost: float


def measures_memory(none: MemoryStanding, memories: Sequence[MemoryStanding]) -> bool:
    best = max((memory.found for memory in memories), default=0)
    return none.found + FEWER_WITHOUT <= best


def takes_part(memory: MemoryStanding) -> bool:
    enough = memory.faults > 0 and 10 * memory.found >= 7 * memory.faults
    return enough and memory.accused <= MOST_ACCUSED


def decide_memory(
    none: MemoryStanding | None, memories: Sequence[MemoryStanding]
) -> MemoryStanding | None:
    if none is None or not measures_memory(none, memories):
        return None
    taking_part = [memory for memory in memories if takes_part(memory)]
    if not taking_part:
        return None
    most = max(memory.found for memory in taking_part)
    tied = [memory for memory in taking_part if memory.found >= most - 1]
    return min(tied, key=lambda memory: (-memory.deep, memory.cost))
