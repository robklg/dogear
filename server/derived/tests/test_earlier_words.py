"""Which words a challenge asks, and what its answers tell of them."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.score import Part, Score, total_earned
from dogear_derived.words import learned_at, to_ask_again, to_check
from dogear_domain.identifiers import BookId, ChallengeId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language
from dogear_domain.words import Asking, RecordedWord

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
ENGLISH = Language("en")
DUTCH = Language("nl")
CHALLENGE = ChallengeId(UUID(int=900))


def day(number: int) -> date:
    return (START + timedelta(days=number)).date()


def session(number: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=100 + number))


def word(number: int, on: int, *, text: str = "", language: Language = ENGLISH) -> RecordedWord:
    at = START + timedelta(days=on)
    return RecordedWord(
        id=UnknownWordId(UUID(int=number)),
        text=text or f"word{number}",
        way="typed",
        session=session(on),
        book=BookId(UUID(int=1)),
        language=language,
        named_at=at + timedelta(minutes=30),
        started_at=at,
        day=at.date(),
    )


def asked(number: int, on: int, *, right: bool | None = None) -> Asking:
    at = START + timedelta(days=on)
    return Asking(UnknownWordId(UUID(int=number)), session(on), at, at.date(), right)


def checked(number: int, on: int, *, right: bool) -> Asking:
    """An answer in a challenge, on that day."""
    at = START + timedelta(days=on, hours=1)
    return Asking(UnknownWordId(UUID(int=number)), CHALLENGE, at, at.date(), right)


def check(words: Sequence[RecordedWord], askings: Sequence[Asking], on: int = 20) -> list[int]:
    return [each.int for each in to_check(words, askings, ENGLISH, day(on))]


def named(count: int) -> tuple[list[RecordedWord], list[Asking]]:
    """Words named on the days 0, 1 and on, each with its question."""
    words = [word(number, number) for number in range(1, count + 1)]
    return words, [asked(number, number) for number in range(1, count + 1)]


@pytest.mark.requirement("CHAL-007")
def test_a_check_takes_five_words_or_none() -> None:
    assert check(*named(4)) == []
    assert check(*named(5)) == [1, 2, 3, 4, 5]
    assert check(*named(7)) == [1, 2, 3, 4, 5]


@pytest.mark.requirement("CHAL-007")
def test_a_word_of_today_and_one_asked_today_wait() -> None:
    words, askings = named(5)

    assert check(words, askings, 5) == []
    assert check(words, [*askings, checked(1, 6, right=False)], 6) == []
    assert check(words, askings, 6) == [1, 2, 3, 4, 5]


@pytest.mark.requirement("CHAL-007")
def test_only_words_of_the_language_count_each_once() -> None:
    words, askings = named(4)
    dutch = word(5, 0, language=DUTCH)
    twice = word(6, 9, text="Word1!")

    assert check([*words, dutch, twice], [*askings, asked(5, 0), asked(6, 9)]) == []


@pytest.mark.requirement("CHAL-007")
def test_a_word_without_a_question_is_left_out() -> None:
    words, askings = named(5)

    assert check(words, askings[1:]) == []


@pytest.mark.requirement("CHAL-007")
def test_the_words_that_are_not_learned_come_first_the_longest_ago_first() -> None:
    words, askings = named(7)
    askings = [*askings, checked(1, 10, right=True), checked(2, 15, right=False)]

    assert check(words, askings) == [3, 4, 5, 6, 7]
    assert check(words[:5], askings) == [3, 4, 5, 2, 1]


@pytest.mark.requirement("WORD-003")
def test_a_right_answer_in_a_challenge_makes_a_word_learned_and_a_wrong_one_not() -> None:
    words = [word(1, 0, text="morsel"), word(2, 0, text="flattery")]

    found = learned_at(words, [checked(1, 3, right=True), checked(2, 3, right=False)])

    assert found == {("morsel", ENGLISH): (START + timedelta(days=3, hours=1), CHALLENGE)}


@pytest.mark.requirement("WORD-004")
def test_a_word_answered_wrong_in_a_challenge_is_asked_the_next_day_and_not_before() -> None:
    words = [word(1, 0)]
    askings = [asked(1, 0, right=True), checked(1, 3, right=False)]

    assert to_ask_again(words, askings, ENGLISH, session(9), day(3)) == []
    assert to_ask_again(words, askings, ENGLISH, session(9), day(4)) == [words[0].id]


@pytest.mark.requirement("SCORE-005")
def test_the_total_earned_adds_the_points_of_the_challenges_to_the_scores() -> None:
    assert total_earned([Score((Part("reading", 40),))], 30) == 70
    assert total_earned([], 15) == 15
