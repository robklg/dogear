"""The instructions and the format of the search for the hard words of a passage."""

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

VERSION = "hard-words-1"
# Room for the thinking of the model and a dozen words.
MAX_TOKENS = 4000
EFFORT: Literal["low", "medium", "high"] = "low"
DEFAULT_MODEL = "claude-haiku-5-5"

HARD_WORDS = (
    "You get a passage of a book in {book} that a child {ages} has just read. List the words of "
    "it that such a child may well not know, the hardest first, twelve at most, exactly as "
    "printed. Leave out names, words that the passage itself explains, and words in another form "
    "of one that you listed. "
)


class Answer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    words: list[str]
