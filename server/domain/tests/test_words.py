from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import count
from uuid import UUID

import pytest

from dogear_domain.identifiers import ReadingSessionId, UnknownWordId
from dogear_domain.reading import word_key
from dogear_domain.words import LONGEST_WORD, MOST_WORDS_NAMED, NamedWords, Way, named_words

SESSION = ReadingSessionId(UUID(int=1))
AT = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)


def named(*texts: str, way: Way = "typed") -> NamedWords:
    numbers = count(1)
    return named_words(
        SESSION,
        [(text, way) for text in texts],
        word_key,
        lambda: UnknownWordId(UUID(int=next(numbers))),
        AT,
    )


def texts(found: NamedWords) -> Sequence[str]:
    return [word.text for word in found.words]


@pytest.mark.requirement("WORD-001")
def test_each_word_is_recorded_with_the_way_in_which_it_was_named() -> None:
    found = named_words(
        SESSION,
        [("flattery", "typed"), ("morsel", "suggested"), ("perched", "underlined")],
        word_key,
        lambda: UnknownWordId(UUID(int=9)),
        AT,
    )

    assert (found.session, found.named_at) == (SESSION, AT)
    assert [(word.text, word.way) for word in found.words] == [
        ("flattery", "typed"),
        ("morsel", "suggested"),
        ("perched", "underlined"),
    ]


@pytest.mark.requirement("WORD-001")
def test_an_empty_list_records_that_the_reader_looked() -> None:
    assert named().words == ()


@pytest.mark.requirement("WORD-002")
def test_the_first_five_different_words_are_kept() -> None:
    assert MOST_WORDS_NAMED == 5
    assert texts(named("one", "two", "three", "four", "five", "six")) == [
        "one",
        "two",
        "three",
        "four",
        "five",
    ]


@pytest.mark.requirement("WORD-002")
@pytest.mark.parametrize("left_out", ["Fox!", " fox ", "", "   ", "...", "42", "a" * 61])
def test_a_double_and_a_text_that_is_no_word_are_left_out(left_out: str) -> None:
    assert texts(named("fox", left_out, "crow")) == ["fox", "crow"]


@pytest.mark.requirement("WORD-002")
def test_a_word_of_the_longest_length_is_kept_without_the_space_around_it() -> None:
    assert LONGEST_WORD == 60
    assert texts(named(f"  {'a' * 60}  ")) == ["a" * 60]


@pytest.mark.requirement("WORD-002")
def test_the_words_that_are_left_out_take_no_place_among_the_five() -> None:
    assert texts(named("...", "one", "One", "two", "three", "four", "five")) == [
        "one",
        "two",
        "three",
        "four",
        "five",
    ]
