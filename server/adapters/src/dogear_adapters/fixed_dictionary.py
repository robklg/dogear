"""A dictionary that asks nobody, for local runs and tests of the whole app."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import override

from dogear_application.ports import Dictionary, DictionaryEntry, DictionaryRejection
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected


@dataclass(frozen=True, slots=True)
class FixedDictionary(Dictionary):
    """An invented entry for each word, without a source."""

    @property
    @override
    def name(self) -> str:
        return "fixed"

    @property
    @override
    def languages(self) -> frozenset[Language]:
        return frozenset({Language("nl"), Language("en")})

    @override
    async def look_up(
        self, language: Language, words: Sequence[str]
    ) -> Mapping[str, DictionaryEntry] | Rejected[DictionaryRejection]:
        return {word: DictionaryEntry(f"# An invented meaning of {word}.", ()) for word in words}
