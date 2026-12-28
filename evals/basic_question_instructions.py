"""The instructions of the model that answers basic questions, and the formats of its answers.

The model has not read the passage. It gets the gist, what a reader who followed
the passage tells from memory, or it gets no text at all.
"""

from collections.abc import Sequence
from typing import Literal

from evals.cases import Record
from evals.instructions import MATERIAL, tagged
from evals.question_instructions import LETTERS, Letter

type Choice = Literal["a", "b", "c", "none"]


class Chosen(Record):
    number: int
    option: Choice


class FromGist(Record):
    questions: tuple[Chosen, ...]


class Guessed(Record):
    number: int
    option: Letter


class Guesses(Record):
    questions: tuple[Guessed, ...]


FROM_GIST = (
    "What somebody remembers of a passage of a book follows, and numbered multiple-choice "
    "questions on that passage. You have not read the passage. Give for each question the option "
    "that what they remember says or that clearly follows from it, and none where it does not "
    "settle the question. Use nothing else that you know. Give one entry for each question, in "
    "the order of their numbers. " + MATERIAL
)
WITHOUT_A_TEXT = (
    "Numbered multiple-choice questions on a passage of a book follow. You have not read the "
    "passage. Give for each question the option that you take to be right; always choose one. "
    "Give one entry for each question, in the order of their numbers. " + MATERIAL
)


def numbered(questions: Sequence[tuple[str, Sequence[str]]]) -> str:
    """Each question as its text and its options, without the marked one."""
    blocks = "\n\n".join(
        "\n".join(
            [
                f"{number}. {text}",
                *(f"{letter}) {option}" for letter, option in zip(LETTERS, options, strict=True)),
            ]
        )
        for number, (text, options) in enumerate(questions, start=1)
    )
    return tagged("questions", blocks)


def gist_content(gist: str, questions: Sequence[tuple[str, Sequence[str]]]) -> str:
    return f"{tagged('remembered', gist)}\n\n{numbered(questions)}"
