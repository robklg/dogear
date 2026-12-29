from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.words import (
    CollectionWord,
    collection,
    collection_word,
    held_by,
    learned_at,
    learned_of,
    learned_up_to,
    named_in,
    to_ask_again,
)
from dogear_domain.assessment import Explanation
from dogear_domain.identifiers import BookId, ChallengeId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language
from dogear_domain.reading import Words, quoted_words
from dogear_domain.words import Asking, RecordedWord

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
ENGLISH = Language("en")
DUTCH = Language("nl")


def day(number: int) -> date:
    return (START + timedelta(days=number)).date()


def session(number: int) -> ReadingSessionId:
    """The reading session on the day of that number."""
    return ReadingSessionId(UUID(int=100 + number))


def word(
    number: int, text: str, on: int, *, language: Language = ENGLISH, book: int = 1
) -> RecordedWord:
    at = START + timedelta(days=on)
    return RecordedWord(
        id=UnknownWordId(UUID(int=number)),
        text=text,
        way="typed",
        session=session(on),
        book=BookId(UUID(int=book)),
        language=language,
        named_at=at + timedelta(minutes=30),
        started_at=at,
        day=at.date(),
    )


def asked(number: int, on: int, *, right: bool | None) -> Asking:
    """A word question about the word of that number, in the reading session of that day."""
    at = START + timedelta(days=on)
    return Asking(UnknownWordId(UUID(int=number)), session(on), at, at.date(), right)


def learned(words: Sequence[RecordedWord], askings: Sequence[Asking]) -> set[str]:
    return {key for key, _ in learned_at(words, askings)}


def again(
    words: Sequence[RecordedWord],
    askings: Sequence[Asking],
    on: int,
    language: Language = ENGLISH,
) -> list[int]:
    found = to_ask_again(words, askings, language, session(on), day(on))
    return [each.int for each in found]


@pytest.mark.requirement("WORD-003")
def test_a_right_answer_in_the_reading_session_of_the_word_does_not_make_it_learned() -> None:
    assert learned([word(1, "morsel", 0)], [asked(1, 0, right=True)]) == set()


@pytest.mark.requirement("WORD-003")
def test_a_right_answer_when_asked_again_makes_a_word_learned() -> None:
    askings = [asked(1, 0, right=False), asked(1, 2, right=True)]

    found = learned_at([word(1, "Morsel!", 0)], askings)

    assert found == {("morsel", ENGLISH): (START + timedelta(days=2), session(2))}


@pytest.mark.requirement("WORD-003")
def test_a_word_is_learned_from_the_first_right_answer_when_asked_again() -> None:
    askings = [
        asked(1, 6, right=True),
        asked(1, 2, right=False),
        asked(1, 4, right=True),
    ]

    found = learned_at([word(1, "morsel", 0)], askings)

    assert found[("morsel", ENGLISH)][1] == session(4)


@pytest.mark.requirement("WORD-003")
def test_an_unanswered_question_and_one_of_a_deleted_word_count_as_nothing() -> None:
    askings = [asked(1, 2, right=None), asked(9, 3, right=True)]

    assert learned([word(1, "morsel", 0)], askings) == set()


@pytest.mark.requirement("WORD-003")
def test_the_same_letters_in_two_book_languages_are_two_words() -> None:
    words = [word(1, "die", 0), word(2, "die", 1, language=DUTCH)]

    assert set(learned_at(words, [asked(2, 3, right=True)])) == {("die", DUTCH)}


@pytest.mark.requirement("WORD-003")
def test_a_word_that_is_named_again_after_it_was_learned_stays_learned() -> None:
    words = [word(1, "morsel", 0), word(2, "morsel", 4)]

    assert learned(words, [asked(1, 2, right=True), asked(2, 4, right=False)]) == {"morsel"}


@pytest.mark.requirement("STAT-009")
def test_a_reading_session_counts_the_words_of_its_language_learned_up_to_it() -> None:
    words = [word(1, "morsel", 0), word(2, "flattery", 0), word(3, "raaf", 0, language=DUTCH)]
    askings = [asked(1, 2, right=True), asked(2, 4, right=True), asked(3, 2, right=True)]
    found = learned_at(words, askings)

    def up_to(on: int) -> int | None:
        return learned_up_to(found, ENGLISH, session(on), START + timedelta(days=on))

    assert [up_to(1), up_to(2), up_to(3), up_to(4), up_to(5)] == [None, 1, 1, 2, 2]


@pytest.mark.requirement("WORD-004")
def test_a_word_is_asked_again_a_day_later_and_not_on_the_same_day() -> None:
    words = [word(1, "morsel", 0)]
    askings = [asked(1, 0, right=True)]

    assert to_ask_again(words, askings, ENGLISH, session(9), day(0)) == []
    assert again(words, askings, 1) == [1]


@pytest.mark.requirement("WORD-004")
def test_a_word_waits_a_day_after_it_was_asked_last_also_without_an_answer() -> None:
    words = [word(1, "morsel", 0)]
    askings = [asked(1, 0, right=True), asked(1, 3, right=None)]

    assert to_ask_again(words, askings, ENGLISH, session(9), day(3)) == []
    assert again(words, askings, 4) == [1]


@pytest.mark.requirement("WORD-004")
def test_three_words_are_asked_again_the_longest_ago_first() -> None:
    words = [word(1, "a", 3), word(2, "b", 1), word(3, "c", 2), word(4, "d", 0)]
    askings = [asked(number, on, right=False) for number, on in ((1, 3), (2, 1), (3, 2), (4, 0))]

    assert again(words, askings, 9) == [4, 2, 3]


@pytest.mark.requirement("WORD-004")
def test_a_word_of_another_book_in_the_language_is_asked_and_of_another_language_not() -> None:
    words = [word(1, "morsel", 0, book=7), word(2, "raaf", 0, language=DUTCH)]
    askings = [asked(1, 0, right=True), asked(2, 0, right=True)]

    assert again(words, askings, 2) == [1]
    assert again(words, askings, 2, DUTCH) == [2]


@pytest.mark.requirement("WORD-004")
def test_a_learned_word_is_asked_again_only_once_it_is_named_again() -> None:
    words = [word(1, "morsel", 0)]
    askings = [asked(1, 0, right=True), asked(1, 2, right=True)]

    assert again(words, askings, 5) == []

    words = [*words, word(2, "morsel", 6)]
    askings = [*askings, asked(2, 6, right=True)]

    assert again(words, askings, 8) == [2]
    assert again(words, [*askings, asked(2, 8, right=True)], 12) == []


@pytest.mark.requirement("WORD-004")
def test_a_word_of_the_reading_session_itself_is_not_asked_again() -> None:
    words = [word(1, "morsel", 0), word(2, "morsel", 5)]

    assert again(words, [asked(1, 0, right=True)], 5) == []


@pytest.mark.requirement("WORD-004")
def test_a_word_without_a_question_is_not_asked_and_an_earlier_question_of_it_is() -> None:
    assert again([word(1, "morsel", 0)], [], 5) == []

    words = [word(1, "morsel", 0), word(2, "morsel", 2)]

    assert again(words, [asked(1, 0, right=True)], 5) == [1]


@pytest.mark.requirement("WORD-005")
@pytest.mark.parametrize(
    ("text", "held"), [("Morsel", True), ("a morsel", True), ("cheese morsel", False)]
)
def test_a_passage_holds_a_word(*, text: str, held: bool) -> None:
    sentence = "The crow held a morsel of cheese."
    passage: list[Words] = [[(each, 3) for each in quoted_words(sentence)]]

    assert held_by(passage, text) is held


@pytest.mark.requirement("WORD-008")
def test_the_collection_holds_each_word_once_the_one_named_last_first() -> None:
    words = [word(1, "morsel", 0), word(2, "flattery", 1), word(3, "Morsel.", 2)]

    found = collection(words, [asked(1, 1, right=True)])

    assert [(each.newest.id.int, each.learned) for each in found] == [(3, True), (2, False)]
    assert [naming.id.int for naming in found[0].namings] == [3, 1]


def learned_in(words: Sequence[RecordedWord], askings: Sequence[Asking], *on: int) -> int:
    """How many of the words named in the reading sessions of these days are learned."""
    return learned_of(words, learned_at(words, askings), {session(number) for number in on})


@pytest.mark.requirement("SES-016")
def test_a_learned_word_that_was_named_twice_counts_once() -> None:
    words = [word(1, "morsel", 0), word(2, "Morsel!", 1)]

    assert learned_in(words, [asked(1, 2, right=True)], 0, 1) == 1


@pytest.mark.requirement("SES-016")
def test_a_learned_word_of_another_reading_session_does_not_count() -> None:
    words = [word(1, "morsel", 0), word(2, "flattery", 1)]
    askings = [asked(1, 2, right=True), asked(2, 2, right=True)]

    assert learned_in(words, askings, 1) == 1


@pytest.mark.requirement("SES-016")
def test_a_word_that_is_not_learned_does_not_count() -> None:
    assert learned_in([word(1, "morsel", 0)], [asked(1, 2, right=False)], 0) == 0


@pytest.mark.requirement("SES-016")
def test_the_same_letters_in_another_language_do_not_count() -> None:
    words = [word(1, "brand", 0), word(2, "brand", 1, language=DUTCH)]

    assert learned_in(words, [asked(2, 2, right=True)], 0) == 0


@pytest.mark.requirement("WORD-008")
def test_words_of_one_hand_in_keep_their_order() -> None:
    words = [word(1, "morsel", 0), word(2, "flattery", 0)]

    assert [each.newest.text for each in collection(words, [])] == ["morsel", "flattery"]


@pytest.mark.requirement("SES-021")
def test_the_words_of_a_reading_session_stand_once_each_in_the_order_of_its_hand_in() -> None:
    words = [
        word(1, "morsel", 0),
        word(2, "owl", 1),
        word(3, "flattery", 2),
        word(4, "Morsel!", 2),
        word(5, "morsel", 2),
        word(6, "morsel", 3),
    ]

    found = named_in(words, [], session(2))

    assert [[naming.id.int for naming in each.namings] for each in found] == [[3], [4, 5]]


@pytest.mark.requirement("SES-021")
def test_a_word_of_a_reading_session_is_learned_by_what_came_later() -> None:
    words = [word(1, "morsel", 0), word(2, "flattery", 0), word(3, "morsel", 4)]
    askings = [asked(3, 6, right=True), asked(2, 0, right=True)]

    found = named_in(words, askings, session(0))

    assert [(each.newest.text, each.learned) for each in found] == [
        ("morsel", True),
        ("flattery", False),
    ]


@pytest.mark.requirement("SES-021", "WORD-003")
def test_a_word_of_a_reading_session_is_learned_by_a_challenge_too() -> None:
    at = START + timedelta(days=5)
    challenge = ChallengeId(UUID(int=9))
    in_challenge = Asking(UnknownWordId(UUID(int=1)), challenge, at, at.date(), right=True)

    (found,) = named_in([word(1, "morsel", 0)], [in_challenge], session(0))

    assert found.learned


@pytest.mark.requirement("SES-021")
def test_a_reading_session_without_a_named_word_has_none() -> None:
    assert list(named_in([word(1, "morsel", 0)], [], session(1))) == []


def explanation(number: int, text: str, quote: str) -> Explanation:
    page = 12 if quote else None
    return Explanation(UnknownWordId(UUID(int=number)), text, quote, page)


@pytest.mark.requirement("WORD-008", "SES-021")
def test_a_word_is_told_with_the_explanation_of_a_sentence_before_a_general_one() -> None:
    (found,) = collection([word(1, "morsel", 0, book=7), word(2, "morsel", 1, book=8)], [])
    general = explanation(2, "A small bit.", "")
    of_sentence = explanation(1, "A bit of cheese.", "A morsel of cheese.")
    naming = UnknownWordId(UUID(int=2))

    told = collection_word(found, {naming: general, of_sentence.word: of_sentence})

    assert told == CollectionWord(
        naming,
        "morsel",
        ENGLISH,
        BookId(UUID(int=7)),
        learned=False,
        explanation="A bit of cheese.",
        quote="A morsel of cheese.",
        page=12,
    )
    assert collection_word(found, {naming: general}) == CollectionWord(
        naming, "morsel", ENGLISH, BookId(UUID(int=8)), learned=False, explanation="A small bit."
    )
    assert collection_word(found, {}) == CollectionWord(
        naming, "morsel", ENGLISH, BookId(UUID(int=8)), learned=False
    )
