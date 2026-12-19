"""The language of a text, as an ISO 639 code such as ``en``, ``nl`` or ``fr``."""

from typing import Literal, NewType

from dogear_domain.rejection import Rejected

CODE_LENGTHS = (2, 3)

Language = NewType("Language", str)
type LanguageRejection = Literal["language_malformed"]


def parse_language(code: str) -> Language | Rejected[LanguageRejection]:
    normalised = code.strip().lower()
    if len(normalised) in CODE_LENGTHS and normalised.isascii() and normalised.isalpha():
        return Language(normalised)
    return Rejected("language_malformed")
