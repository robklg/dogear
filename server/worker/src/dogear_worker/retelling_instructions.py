"""The instructions and the format of a retelling."""

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

VERSION = "retelling-2"
# Room for the thinking of the model and a few sentences.
MAX_TOKENS = 4000
EFFORT: Literal["low", "medium", "high"] = "low"
DEFAULT_MODEL = "claude-sonnet-5-6"

RETELLING = (
    "{reader} read a part of a book some time ago and now reads on. From the notes on that part, "
    "bring back to the reader what they read, so that they can follow the book again. Decide what "
    "matters in this text, whatever kind of text it is, and tell it as the text holds it "
    "together: what belongs to what, and what rests on what. Write in {language}, in three to six "
    "sentences and at most 120 words in all. Choose words and a tone that suit this reader and "
    "this text: the reader reads them easily, and they are no simpler than this reader and this "
    "text ask for. Keep names as the notes give them. Tell only what the notes say, and give what "
    "somebody believes or claims as theirs. Do not speak about the reader, do not ask a question, "
    "and do not guess what comes next. "
)


class Answer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    text: str
