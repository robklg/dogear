from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from dogear_domain.challenges import (
    ChallengeAnswer,
    ChallengeChoice,
    acceptance,
    answer_challenge,
)
from dogear_domain.rejection import Rejected

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)


def answered(choice: ChallengeChoice, on: int = 0, hour: int = 0) -> ChallengeAnswer:
    at = START + timedelta(days=on, hours=hour)
    return ChallengeAnswer(choice, at, at.date())


def after(
    answers: Sequence[ChallengeAnswer], new: ChallengeAnswer, *, replaced: bool = False
) -> Sequence[ChallengeAnswer]:
    found = answer_challenge(answers, new, replaced=replaced)
    assert not isinstance(found, Rejected)
    return found


@pytest.mark.requirement("CHAL-002")
@pytest.mark.parametrize("choice", ["accepted", "postponed", "skipped"])
def test_an_answer_is_recorded_and_a_repeat_changes_nothing(choice: ChallengeChoice) -> None:
    first = after((), answered(choice))

    again = after(first, answered(choice, hour=1))

    assert first == again == (answered(choice),)


@pytest.mark.requirement("CHAL-002")
@pytest.mark.parametrize(
    ("first", "other"),
    [
        ("accepted", "skipped"),
        ("accepted", "postponed"),
        ("skipped", "accepted"),
        ("skipped", "postponed"),
    ],
)
def test_another_answer_after_a_final_one_is_refused(
    first: ChallengeChoice, other: ChallengeChoice
) -> None:
    found = answer_challenge((answered(first),), answered(other, on=1), replaced=False)

    assert found == Rejected("challenge_answered")


@pytest.mark.requirement("CHAL-002")
def test_a_reader_accepts_after_two_postponements() -> None:
    answers = after((), answered("postponed"))
    answers = after(answers, answered("postponed", on=1))

    answers = after(answers, answered("accepted", on=2))

    assert [each.choice for each in answers] == ["postponed", "postponed", "accepted"]
    assert acceptance(answers) == answered("accepted", on=2)


@pytest.mark.requirement("CHAL-002")
@pytest.mark.parametrize("choice", ["accepted", "postponed", "skipped"])
def test_a_first_final_answer_after_a_newer_offer_is_refused(choice: ChallengeChoice) -> None:
    found = answer_challenge((answered("postponed"),), answered(choice, on=9), replaced=True)

    assert found == Rejected("challenge_replaced")


@pytest.mark.requirement("CHAL-002")
def test_a_repeat_of_an_acceptance_after_a_newer_offer_gives_the_recorded_state() -> None:
    first = (answered("accepted"),)

    assert after(first, answered("accepted", on=9), replaced=True) == first
