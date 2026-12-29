"""The instructions and the format of the rewording of questions.

A model that writes questions in one language about a passage in another follows
the phrasing of the passage. The rewording sees the questions and not the passage.
The evaluation of `evals/` measures these, so a change comes with a new version and
a new measurement. The evaluation imports them from here.
"""

from collections.abc import Sequence
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from dogear_worker.story_note_instructions import MATERIAL, language_name
from dogear_worker_contract.assessment import AskedQuestion

VERSION = "rewording-1"
# The model that met the rule of `evals/question_wording_decision.py`, with its effort. None: no
# rewording is asked. No environment variable names it, because the rule is met by a model, an
# effort and a wording together.
MODEL: str | None = "claude-sonnet-5-6"
EFFORT: Literal["low", "medium", "high"] = "low"
MAX_TOKENS = 4000

REWORDING = (
    "In <questions> are multiple-choice questions about a book in {book}, written in {own} for a "
    "child {ages}, with three options each. Their writer read the book while writing, and some of "
    "the {own} follows the {book}. Write each question and its options as a native writer of "
    "{own} for children would word them, in words that a child {ages} reads easily, with the same "
    "meaning. Leave one that reads well as it is. Keep the numbers and the order of the "
    "options. " + MATERIAL
)


class RewordedQuestion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    # The number of the question in the material, from 1.
    number: int
    question: str
    options: tuple[str, ...]


class Reworded(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    items: tuple[RewordedQuestion, ...]


def rewording_for(book: str, own: str, ages: str) -> str:
    """What the model is asked about questions in the language `own` on a book in `book`.

    The languages are codes of ISO 639-1, and `ages` says in words who reads.
    """
    return REWORDING.format(book=language_name(book), own=language_name(own), ages=ages)


def questions_material(questions: Sequence[AskedQuestion]) -> str:
    """The questions with their options, numbered from 1, and nothing else of an assessment."""
    numbered = "\n\n".join(
        f"{number}. {asked.question}\n" + "\n".join(f"   - {option}" for option in asked.options)
        for number, asked in enumerate(questions, start=1)
    )
    return f"<questions>\n{numbered}\n</questions>"
