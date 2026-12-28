"""What a model returned, beside the response or the refusal of the worker.

Each of the three requests about a photo of pages or a reading session has a
second path. It takes the same request message, and answers with the same
response, or the same `Problem`, and the raw answer of each attempt that a
model answered.
"""

from typing import Annotated

from pydantic import Field

from dogear_worker_contract.assessment import ASSESSMENT_PATH
from dogear_worker_contract.message import Message
from dogear_worker_contract.page_reading import PAGE_READING_PATH
from dogear_worker_contract.problem import Problem
from dogear_worker_contract.underlines import UNDERLINES_PATH

PAGE_READING_RAW_PATH = f"{PAGE_READING_PATH}/with-raw-answers"
UNDERLINES_RAW_PATH = f"{UNDERLINES_PATH}/with-raw-answers"
ASSESSMENT_RAW_PATH = f"{ASSESSMENT_PATH}/with-raw-answers"
# The longest text of one raw answer. The worker cuts a longer one.
RAW_ANSWER_MAX_LENGTH = 200_000
# The most raw answers beside one response or refusal.
RAW_ANSWERS_MAX = 10


class RawAnswer(Message):
    """What a model returned to one request, before the worker checked it."""

    text: Annotated[str, Field(max_length=RAW_ANSWER_MAX_LENGTH)]
    stop_reason: Annotated[str, Field(min_length=1)]
    model_id: Annotated[str, Field(min_length=1)]
    instructions_version: Annotated[str, Field(min_length=1)]


type RawAnswerList = Annotated[list[RawAnswer], Field(max_length=RAW_ANSWERS_MAX)]


class WithRawAnswers[Answer: Message](Message):
    answer: Answer
    raw_answers: RawAnswerList


class RefusedWithRawAnswers(Message):
    problem: Problem
    raw_answers: RawAnswerList
