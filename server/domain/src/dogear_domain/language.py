"""The language of a text, as a code of ISO 639-1 such as ``en``, ``nl`` or ``fr``.

One language has one code. The codes come from ``pycountry``, which no other
module uses. ISO 639-2 codes, which a catalogue gives, are mapped to ISO 639-1;
a language without an ISO 639-1 code has none.
"""

from collections.abc import Sequence
from typing import Literal, NewType

import pycountry
from pycountry.db import Data, Database

from dogear_domain.rejection import Rejected

BOOK_LANGUAGES_MAX = 10

Language = NewType("Language", str)


type LanguageRejection = Literal["language_malformed"]
type BookLanguagesRejection = (
    LanguageRejection
    | Literal["book_languages_empty", "book_languages_too_many", "book_languages_repeated"]
)


# ISO 639-1 withdrew these codes, but ``pycountry`` still lists them. A reader picks
# ``sr``, ``hr`` or ``bs`` for Serbo-Croatian, so one language keeps one code.
WITHDRAWN = frozenset({"sh"})

# ``pycountry`` leaves the type of an entry open. Taking ``get`` from the base class fixes it.
entry_of = Database[Data].get


def parse_language(code: str) -> Language | Rejected[LanguageRejection]:
    normalised = code.strip().lower()
    if normalised in WITHDRAWN or entry_of(pycountry.languages, alpha_2=normalised) is None:
        return Rejected("language_malformed")
    return Language(normalised)


def iso_639_1_of(code: str) -> Language | None:
    """The language of an ISO 639-2 code, or none when it has no ISO 639-1 code."""
    normalised = code.lower()
    entry = entry_of(pycountry.languages, alpha_3=normalised) or entry_of(
        pycountry.languages, bibliographic=normalised
    )
    if entry is None or "alpha_2" not in dir(entry):
        return None
    code = entry.alpha_2
    return None if code in WITHDRAWN else Language(code)


def parse_book_languages(
    codes: Sequence[str],
) -> tuple[Language, ...] | Rejected[BookLanguagesRejection]:
    """The book languages of an account: one to ten distinct languages, in the order given."""
    if not codes:
        return Rejected("book_languages_empty")
    if len(codes) > BOOK_LANGUAGES_MAX:
        return Rejected("book_languages_too_many")
    languages: list[Language] = []
    for code in codes:
        language = parse_language(code)
        if isinstance(language, Rejected):
            return language
        languages.append(language)
    if len(set(languages)) != len(languages):
        return Rejected("book_languages_repeated")
    return tuple(languages)


def bibliographic_code_of(language: Language) -> str:
    """The ISO 639-2/B code of a language, which a catalogue filters by."""
    entry = entry_of(pycountry.languages, alpha_2=language)
    if entry is None:
        raise ValueError("a language that is not of ISO 639-1")
    return str(entry.bibliographic if "bibliographic" in dir(entry) else entry.alpha_3)
