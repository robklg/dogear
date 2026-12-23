from dataclasses import replace

import pytest

from evals.decision import Standing, decide, majority, taking_part

pytestmark = pytest.mark.requirement("EVAL-003")


def standing(name: str) -> Standing:
    return Standing(name, found=12, faults=12, accused=0, needless=0, seconds=5.0, cost=0.01)


def winner(*standings: Standing) -> str | None:
    chosen = decide(standings)
    return chosen.name if chosen else None


@pytest.mark.parametrize(("found", "chosen"), [(6, None), (7, "a")], ids=["under", "at 70 %"])
def test_a_configuration_finds_at_least_seven_of_ten(found: int, chosen: str | None) -> None:
    assert winner(replace(standing("a"), found=found, faults=10)) == chosen


def test_fewer_false_accusations_win_over_more_faults_found() -> None:
    often = replace(standing("a"), accused=3)

    assert winner(often, replace(standing("b"), found=9, accused=1)) == "b"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            replace(standing("a"), accused=1, needless=2),
            replace(standing("b"), accused=0, needless=3),
        ),
        (replace(standing("a"), seconds=4.0), replace(standing("b"), seconds=6.0, cost=0.001)),
        (replace(standing("a"), cost=0.01), replace(standing("b"), cost=0.02)),
    ],
    ids=["one accusation is a tie, then needless", "then waiting time", "then cost"],
)
def test_a_tie_is_decided_in_order(first: Standing, second: Standing) -> None:
    assert winner(second, first) == "a"


def test_nobody_wins_when_nobody_reaches_the_bar() -> None:
    assert winner(replace(standing("a"), found=8), replace(standing("b"), found=0)) is None


def test_a_configuration_without_a_scored_fault_cannot_win() -> None:
    assert winner(replace(standing("a"), found=0, faults=0)) is None


def test_a_configuration_with_too_few_answers_takes_no_part() -> None:
    cases = {f"case {number}" for number in range(10)}
    answered = {
        "whole": cases,
        "one short": cases - {"case 1"},
        "two short": cases - {"case 2", "case 3"},
    }

    names, common = taking_part(answered, len(cases))

    assert names == ["whole", "one short"]
    assert common == cases - {"case 1"}


def test_nobody_takes_part_without_an_answer() -> None:
    assert taking_part({"a": set[str]()}, 4) == ([], set())


@pytest.mark.parametrize(
    ("votes", "outcome"),
    [
        ((True, True, False), True),
        ((True, False, False), False),
        ((True, True), True),
        ((True, False), False),
        ((True,), True),
        ((False,), False),
        ((), None),
    ],
)
def test_two_of_three_repetitions_say_so(votes: tuple[bool, ...], *, outcome: bool | None) -> None:
    assert majority(votes) is outcome
