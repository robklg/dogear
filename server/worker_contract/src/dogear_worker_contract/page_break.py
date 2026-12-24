"""The request to check a page break, and the worker's response.

The request holds the text of two pages and the language of the book, and
nothing about who read them.
"""

from typing import Annotated, Literal

from pydantic import Field

from dogear_worker_contract.page_reading import PAGE_TEXT_MAX_LENGTH
from dogear_worker_contract.summary_assessment import Message

PAGE_BREAK_PATH = "/page-breaks"

type BreakPageText = Annotated[str, Field(min_length=1, max_length=PAGE_TEXT_MAX_LENGTH)]
type BreakAnswer = Literal["runs_on", "does_not", "unclear"]


class PageBreakRequest(Message):
    language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    first: BreakPageText
    second: BreakPageText


class PageBreakResponse(Message):
    answer: BreakAnswer
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]
