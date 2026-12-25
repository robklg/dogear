"""The instructions and the format of a retelling."""

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

VERSION = "retelling-1"
# Room for the thinking of the model and a few sentences.
MAX_TOKENS = 4000
EFFORT: Literal["low", "medium", "high"] = "low"
DEFAULT_MODEL = "claude-sonnet-5-6"

RETELLING = (
    "A child read a part of a book some time ago and now reads on. From the story notes of that "
    "part, remind the child what happened, so that they can follow the story again. Write in "
    "{language}, in three to five short sentences and in words a child knows, in the order in "
    "which it happened. Keep names as the notes give them. Tell only what the notes say, and give "
    "what a character believes as their belief. Do not speak about the child, do not ask a "
    "question, and do not guess what comes next. "
)


class Answer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    text: str
