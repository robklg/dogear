"""The instructions of the judge of explanations, where some words are general ones.

The judge reads the passage, each word with its key and the explanation, and
never the name of the variant that wrote it or an entry of a dictionary.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from evals.instructions import MATERIAL, tagged
from evals.run import JUDGE_TOKENS
from evals.word_instructions import JUDGE_WORDS

__all__ = ["JUDGE", "JUDGE_TOKENS", "Explained", "judge_content"]

GENERAL_ADDITION = (
    "A word that is marked as general does not stand in the passage, and its explanation fits "
    "when it says the usual meaning of the word, as the key does.\n"
)
JUDGE = JUDGE_WORDS.replace(MATERIAL, GENERAL_ADDITION + MATERIAL)


@dataclass(frozen=True)
class Explained:
    """One explanation, as the judge is asked about it."""

    word: str
    meaning: str
    explanation: str
    depends_on: tuple[str, ...] = ()
    general: bool = False


def judge_content(passage: str, words: Sequence[Explained]) -> str:
    """The passage, and each word with its key and its explanation."""
    numbered = "\n\n".join(
        "\n".join(
            [
                f"{number}.",
                f"word: {held.word}",
                f"key: {held.meaning}",
                f"depends on: {', '.join(held.depends_on) or 'none'}",
                *(["general: yes"] if held.general else []),
                f"explanation: {' '.join(held.explanation.split())}",
            ]
        )
        for number, held in enumerate(words, start=1)
    )
    return f"{tagged('passage', passage)}\n\n{tagged('words', numbered)}"
