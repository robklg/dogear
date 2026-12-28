"""The words that a reader did not know, and the numbers of their practice."""

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from dogear_domain.identifiers import BookId, ChallengeId, ReadingSessionId, UnknownWordId
from dogear_domain.language import Language

MOST_WORDS_NAMED = 5
MOST_ASKED_AGAIN = 3
DAYS_BEFORE_ASKED_AGAIN = 1
MOST_SUGGESTED = 8
LONGEST_WORD = 60
# The most words of a term that is looked up in a dictionary.
MOST_WORDS_OF_A_TERM = 4
# The signs beside letters that a word can hold.
SIGNS_OF_A_WORD = frozenset("-'.")
# The typographic forms of an apostrophe and a hyphen.
PLAIN_SIGNS = str.maketrans(
    {
        "\N{RIGHT SINGLE QUOTATION MARK}": "'",
        "\N{LEFT SINGLE QUOTATION MARK}": "'",
        "\N{HYPHEN}": "-",
    }
)
# For how long an answer of a dictionary is taken, and after which it is deleted.
ANSWER_KEPT = timedelta(days=90)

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


def looked_up_as(text: str) -> str | None:
    """The text as a dictionary is asked about it, or None where it may not be sent.

    In lower case and NFC, with single spaces and straight apostrophes, without the
    punctuation at its ends. A longer text can be a sentence of a book or of a reader
    (PRIV-010).
    """
    spaced = " ".join(part for part in text.strip().split(" ") if part)
    composed = unicodedata.normalize("NFC", spaced.translate(PLAIN_SIGNS).lower())
    word = _without_end_punctuation(composed)
    if len(word) > LONGEST_WORD or len(word.split(" ")) > MOST_WORDS_OF_A_TERM:
        return None
    if not all(_may_be_in_a_term(sign) for sign in word):
        return None
    return word if any(sign.isalpha() for sign in word) else None


def _without_end_punctuation(word: str) -> str:
    """A hyphen, an apostrophe and a full stop can belong to a word, as in "'s avonds",
    "vuur-" and "z.o.z.". Apostrophes at both ends are quotation marks, and a full stop at
    the end of a word without another one ends a sentence."""

    def outside(sign: str) -> bool:
        return sign == " " or (unicodedata.category(sign)[0] == "P" and sign not in SIGNS_OF_A_WORD)

    start, end = 0, len(word)
    while start < end and (outside(word[start]) or word[start] == "."):
        start += 1
    while end > start and outside(word[end - 1]):
        end -= 1
    found = word[start:end]
    if len(found) > 1 and found.startswith("'") and found.endswith("'"):
        return _without_end_punctuation(found[1:-1])
    if found.endswith(".") and "." not in found[:-1]:
        return _without_end_punctuation(found[:-1])
    return found


def _may_be_in_a_term(sign: str) -> bool:
    return sign == " " or sign in SIGNS_OF_A_WORD or unicodedata.category(sign)[0] in ("L", "M")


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
