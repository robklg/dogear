"""The words that a reader did not know, and the numbers of their practice."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from dogear_domain.identifiers import BookId, ChallengeId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language

MOST_WORDS_NAMED = 5
MOST_ASKED_AGAIN = 3
DAYS_BEFORE_ASKED_AGAIN = 1
MOST_SUGGESTED = 8
LONGEST_WORD = 60

type Way = Literal["typed", "suggested", "underlined"]
WAYS: tuple[Way, ...] = ("typed", "suggested", "underlined")


def way_named(name: str) -> Way | None:
    return next((way for way in WAYS if way == name), None)


@dataclass(frozen=True, slots=True)
class UnknownWord:
    """A word, or a few words together, that a reader did not know."""

    id: UnknownWordId
    text: str
    way: Way


@dataclass(frozen=True, slots=True)
class NamedWords:
    """A reader looked for unknown words in a reading session, and named these, maybe none."""

    session: ReadingSessionId
    words: tuple[UnknownWord, ...]
    named_at: datetime


@dataclass(frozen=True, slots=True)
class RecordedWord:
    """An unknown word as it was named once, with the reading session that it was named in."""

    id: UnknownWordId
    # The near match where one is stored with the explanation, else the text of the hand-in.
    text: str
    way: Way
    session: ReadingSessionId
    book: BookId
    # The language of the book.
    language: Language
    named_at: datetime
    started_at: datetime
    day: date | None


@dataclass(frozen=True, slots=True)
class Asking:
    """A word question about a named word, in one reading session or challenge.

    For a challenge, `started_at` is the moment of the answer and `day` its date in UTC.
    """

    word: UnknownWordId
    session: ReadingSessionId | ChallengeId
    started_at: datetime
    day: date | None
    # None while it has no answer.
    right: bool | None


def usable_word(text: str) -> str | None:
    """The text as one word, or None where it holds no letter or is too long."""
    word = " ".join(text.split())
    if len(word) > LONGEST_WORD or not any(letter.isalpha() for letter in word):
        return None
    return word


def named_words(
    session: ReadingSessionId,
    given: Sequence[tuple[str, Way]],
    key: Callable[[str], str],
    new_id: Callable[[], UnknownWordId],
    at: datetime,
) -> NamedWords:
    """The first different words of a hand-in. `key` tells which texts are one word.

    Nothing is refused: a text that is no word is left out, as are those beyond the bound.
    """
    found: dict[str, tuple[str, Way]] = {}
    for text, way in given:
        word = usable_word(text)
        if word is not None:
            _ = found.setdefault(key(word), (word, way))
    kept = list(found.values())[:MOST_WORDS_NAMED]
    return NamedWords(session, tuple(UnknownWord(new_id(), word, way) for word, way in kept), at)
