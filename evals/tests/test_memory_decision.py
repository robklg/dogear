from dataclasses import replace

import pytest

from evals.memory_decision import MemoryStanding, decide_memory, measures_memory

pytestmark = pytest.mark.requirement("EVAL-003")

NONE = MemoryStanding("none", found=2, faults=9, accused=0, deep=0, cost=0.01)


def standing(name: str) -> MemoryStanding:
    return MemoryStanding(name, found=9, faults=9, accused=0, deep=5, cost=0.02)


def winner(*memories: MemoryStanding, none: MemoryStanding | None = NONE) -> str | None:
    chosen = decide_memory(none, memories)
    return chosen.name if chosen else None


@pytest.mark.parametrize(("found", "valid"), [(7, True), (8, False)], ids=["two", "one"])
def test_the_set_measures_memory_when_none_finds_two_faults_fewer(
    found: int, *, valid: bool
) -> None:
    none = replace(NONE, found=found)

    assert measures_memory(none, [standing("a")]) is valid
    assert winner(standing("a"), none=none) == ("a" if valid else None)


def test_nothing_is_chosen_without_a_standing_of_none() -> None:
    assert winner(standing("a"), none=None) is None


@pytest.mark.parametrize(("found", "chosen"), [(6, None), (7, "a")], ids=["under", "at 70 %"])
def test_a_memory_finds_seven_faults_of_nine(found: int, chosen: str | None) -> None:
    assert winner(replace(standing("a"), found=found)) == chosen


@pytest.mark.parametrize(("accused", "chosen"), [(1, "a"), (2, None)])
def test_a_memory_calls_one_faultless_summary_wrong_at_most(
    accused: int, chosen: str | None
) -> None:
    assert winner(replace(standing("a"), accused=accused)) == chosen


def test_the_most_faults_found_win() -> None:
    fewer = replace(standing("a"), found=7, deep=9, cost=0.001)

    assert winner(fewer, standing("b")) == "b"


def test_one_fault_apart_is_a_tie_that_the_questions_decide() -> None:
    fewer = replace(standing("a"), found=8, deep=6)

    assert winner(standing("b"), fewer) == "a"


def test_cost_decides_when_the_questions_tie_too() -> None:
    cheaper = replace(standing("a"), found=8, cost=0.01)

    assert winner(standing("b"), cheaper) == "a"


def test_nobody_wins_without_a_memory_that_takes_part() -> None:
    assert winner() is None
