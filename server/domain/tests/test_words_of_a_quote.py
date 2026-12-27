from uuid import UUID

import pytest

from dogear_domain.assessment import Question, QuestionDraft, asked_again, quoted_question
from dogear_domain.identifiers import QuestionId, UnknownWordId
from dogear_domain.reading import holds, word_key


@pytest.mark.requirement("WORD-003")
@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("Flattery!", "flattery"),
        ("“flat-\ntery”,", "flattery"),
        ("well\u2014meant", "well meant"),
        ("a morsel  of cheese", "a morsel of cheese"),
    ],
)
def test_words_are_compared_by_their_letters(text: str, key: str) -> None:
    assert word_key(text) == key


@pytest.mark.requirement("WORD-005")
@pytest.mark.parametrize(
    ("words", "held"),
    [
        ("The", True),
        ("flattery", True),
        ("Fox.", True),
        ("by the", True),
        ("crow flattery", False),
        ("flat", False),
        ("", False),
    ],
)
def test_a_quote_holds_words_that_follow_each_other(*, words: str, held: bool) -> None:
    assert holds("The crow was pleased by the flattery of the fox.", words) is held


@pytest.mark.requirement("QUIZ-007")
def test_a_word_question_keeps_the_word_that_it_asks_about() -> None:
    word = UnknownWordId(UUID(int=7))
    draft = QuestionDraft("What?", ("a", "b", "c"), 0, "The fox", kind="word", word=word)

    question = quoted_question(QuestionId(UUID(int=3)), draft, (True, 2))

    assert question is not None
    assert (question.kind, question.word) == ("word", word)


@pytest.mark.requirement("WORD-004")
def test_a_word_that_is_asked_again_keeps_its_question_with_the_options_turned() -> None:
    word = UnknownWordId(UUID(int=7))
    first = Question(
        QuestionId(UUID(int=3)), "What?", ("a", "b", "c"), 0, "The fox", 2, "word", word
    )

    again = asked_again(first, QuestionId(UUID(int=4)))

    assert again == Question(
        QuestionId(UUID(int=4)), "What?", ("c", "a", "b"), 1, "The fox", 2, "word", word
    )
