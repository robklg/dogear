"""The instructions and the format of the reading of the pages on a photo.

The evaluation of `evals/` imports them from here, so that what it measures is
what the worker asks. The instructions are named parts, joined in their order.
The request is one message with the image first and the instructions after it.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from dogear_worker_contract.page_reading import Framing, Legibility

VERSION = "page-reading-1"
EFFORT: Literal["low", "medium", "high"] = "low"
# Room for two dense pages and for what the model thinks first.
MAX_TOKENS = 8000

OPENING = "The image is a photo of one or two pages of a book that a child has just read. "
TRANSCRIPTION = (
    "Transcribe the body text of each page exactly as printed, in reading order, left page "
    "first. Leave out running heads and page numbers from the text, and give the printed page "
    "number of each page, or null when none is visible or it is a roman numeral. Keep the "
    "line breaks. Never invent or complete text that the image does not show. Read only the "
    "page or the two pages that the photo is of: "
    "leave out a neighbouring page that the edge of the photo cuts off, also the "
    "few words of it that are legible. Include headings and footnotes. When the photo shows "
    "no page of a book, give an empty list. When the photo shows two facing pages, give "
    "both, also when one of them holds only a picture or nothing: its text is then empty. "
    "Never describe a picture. The book is written in the language with the "
    "ISO 639-1 code '{language}'. "
)
FRAMING = (
    "Then judge each page that you transcribed. A neighbouring page is not judged and not "
    "transcribed: leave it out. The framing of a page is 'whole' when all text of the "
    "page is in the photo, also when the edge of the paper is not, or when the page holds a "
    "picture or little text; 'partial' when lines above or below are outside the photo and "
    "each line in the photo is complete; 'clipped' when the edge of the photo cuts words or "
    "letters off its lines. "
)
LEGIBILITY = (
    "Its legibility is 'clear' when you can read every word in the "
    "photo; 'partly' when you cannot read a few words, for instance under a finger or in a "
    "glare; 'poor' when you cannot read many words."
)

FRAMINGS: tuple[Framing, ...] = ("whole", "partial", "clipped")
LEGIBILITIES: tuple[Legibility, ...] = ("clear", "partly", "poor")
JUDGEMENT_RULES = {
    "framing": "framing: one of 'whole', 'partial' or 'clipped'",
    "legibility": "legibility: one of 'clear', 'partly' or 'poor'",
}


def instructions_for(language: str) -> str:
    """What the model is asked about a photo of a book in this language."""
    parts = (OPENING, TRANSCRIPTION, FRAMING, LEGIBILITY)
    return "".join(parts).format(language=language)


# The schema carries this docstring to the model, so a change to it changes the instructions.
class TranscribedPage(BaseModel):
    """The model judges a page after it transcribed it, so the order of the fields matters.

    The schema names the values of a judgement. The worker contract checks them, so that a
    model that breaks them is told which ones exist.
    """

    number: int | None
    text: str
    framing: Annotated[str, Field(json_schema_extra={"enum": list(FRAMINGS)})]
    legibility: Annotated[str, Field(json_schema_extra={"enum": list(LEGIBILITIES)})]


class Transcription(BaseModel):
    """The shape of the answer that the model gives."""

    pages: list[TranscribedPage]
