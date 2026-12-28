"""A question for the orientation of a page, which the worker does not ask.

`evals/results.md` holds what it measured. The names and the docstrings of a
format go to the model with its schema, so the page and the answer have the
names of those of the worker.
"""

from typing import Annotated

from pydantic import BaseModel, Field

from dogear_worker.page_instructions import FRAMINGS, LEGIBILITIES
from dogear_worker_contract.page_reading import Orientation

ORIENTATION = (
    "Look first at how the text stands on the photo. The orientation of a page is the edge of "
    "the photo at which the top of the page lies: 'top' when the text stands upright, 'right', "
    "'bottom' when it stands upside down, 'left'. A tilted page has the edge that is nearest. "
    "Read each page along its own lines, in its own reading order, however it stands. "
)
ORIENTATIONS: tuple[Orientation, ...] = ("top", "right", "bottom", "left")


# The schema carries this docstring to the model, so a change to it changes what is asked.
class TranscribedPage(BaseModel):
    """The model says how a page stands before it transcribes it, and judges it afterwards, so
    the order of the fields matters.

    The schema names the values of a judgement. The worker contract checks them, so that a
    model that breaks them is told which ones exist.
    """

    orientation: Annotated[str, Field(json_schema_extra={"enum": list(ORIENTATIONS)})]
    number: int | None
    text: str
    framing: Annotated[str, Field(json_schema_extra={"enum": list(FRAMINGS)})]
    legibility: Annotated[str, Field(json_schema_extra={"enum": list(LEGIBILITIES)})]


class Transcription(BaseModel):
    """The shape of the answer that the model gives."""

    pages: list[TranscribedPage]
