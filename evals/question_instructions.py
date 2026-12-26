"""The instructions of the judge of the questions, and the format of its answer.

The judge reads the passage alone, and the questions without their stated kind
and without their marked option.
"""

from collections.abc import Sequence
from typing import Literal

from evals.cases import Record
from evals.instructions import MATERIAL, tagged

type Kind = Literal["basic", "inferential"]
type Letter = Literal["a", "b", "c"]
LETTERS: tuple[Letter, ...] = ("a", "b", "c")


class Judged(Record):
    number: int
    kind: Kind
    right: tuple[Letter, ...]


class Judgement(Record):
    questions: tuple[Judged, ...]


JUDGE_QUESTIONS = (
    "A passage of a book and numbered multiple-choice questions on it follow. The questions are "
    "for a child who has just read the passage. Judge each question by the passage alone.\n"
    "kind is basic when the passage states the answer: what happened, to whom, where, or a "
    "reason that the passage gives. It is inferential when the answer follows from the passage "
    "and no sentence states it: why somebody acts, what they feel or want, what something "
    "means.\n"
    "right holds the letter of every option that is right by the passage: none, one or more. An "
    "option is right when the passage states it or it clearly follows from it; an option that "
    "is only possible is not right.\n"
    "Give one entry for each question, in the order of their numbers. " + MATERIAL
)


def judge_content(passage: str, questions: Sequence[tuple[str, Sequence[str]]]) -> str:
    """The passage, and each question as its text and its options."""
    numbered = "\n\n".join(
        "\n".join(
            [
                f"{number}. {text}",
                *(f"{letter}) {option}" for letter, option in zip(LETTERS, options, strict=True)),
            ]
        )
        for number, (text, options) in enumerate(questions, start=1)
    )
    return f"{tagged('passage', passage)}\n\n{tagged('questions', numbered)}"
