"""The instructions of the judge of explanations, and the format of its answer.

The judge reads the passage, each word with its key and the explanation, and
never the name of the variant that wrote it.
"""

from collections.abc import Sequence

from evals.cases import Record
from evals.instructions import MATERIAL, tagged


class JudgedWord(Record):
    number: int
    fits: bool
    names: bool
    adds: bool


class WordJudgement(Record):
    words: tuple[JudgedWord, ...]


JUDGE_WORDS = (
    "A passage of a book follows, and numbered words of it. A child did not know these words and "
    "reads an explanation of each, to understand the sentence that holds it. With each word "
    "stands its key: what the word means in this sentence, and the other words of the sentence "
    "that the meaning depends on, or none. Judge each explanation by the passage and the key. An "
    "explanation may be in another language than the passage.\n"
    "fits is true when the explanation says what the word means in this sentence, as the key "
    "says. The usual meaning alone does not fit where the key says that the sentence does more "
    "with the word.\n"
    "names is true when the explanation names the word or words that the key says the meaning "
    "depends on, also in translation. It is false where the key names none.\n"
    "adds is true when the explanation claims something about the word in this sentence that the "
    "key does not hold, such as a second meaning, a joke or an intention. A plain general "
    "meaning of the word that agrees with the key adds nothing.\n"
    "Give one entry for each word, in the order of their numbers. " + MATERIAL
)


def judge_content(passage: str, words: Sequence[tuple[str, str, Sequence[str], str]]) -> str:
    """The passage, and each word with its key, what it depends on and its explanation."""
    numbered = "\n\n".join(
        "\n".join(
            [
                f"{number}.",
                f"word: {word}",
                f"key: {here}",
                f"depends on: {', '.join(depends_on) or 'none'}",
                f"explanation: {' '.join(explanation.split())}",
            ]
        )
        for number, (word, here, depends_on, explanation) in enumerate(words, start=1)
    )
    return f"{tagged('passage', passage)}\n\n{tagged('words', numbered)}"
