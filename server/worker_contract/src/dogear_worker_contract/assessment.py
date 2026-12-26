"""The request for the assessment of one reading session, and the worker's response.

The request holds the passage, the summary, the notes of what was read before
and the ages that the questions are for, and nothing else about the reader.
"""

from typing import Annotated

from pydantic import Field

from dogear_worker_contract.message import Message
from dogear_worker_contract.story_notes import NoteText, Quote, StoryNotesRequest

ASSESSMENT_PATH = "/assessments"
SUMMARY_MAX_LENGTH = 4000
# The most questions of one kind in a message. How many are asked, the request says.
QUESTIONS_MAX = 20
OPTIONS = 3
# The most findings of one kind.
FINDINGS_MAX = 100
# The highest age that a request names.
AGE_MAX = 120


class AssessmentRequest(StoryNotesRequest):
    """The passage and what happened before, as for story notes, and more."""

    # Absent where the reader handed in without one.
    summary: Annotated[str, Field(min_length=1, max_length=SUMMARY_MAX_LENGTH)] | None
    # The language that the reader reads the findings and the questions in.
    own_language: Annotated[str, Field(pattern="^[a-z]{2}$")]
    youngest: Annotated[int, Field(ge=0, le=AGE_MAX)]
    oldest: Annotated[int, Field(ge=0, le=AGE_MAX)] | None
    # The number of questions of each kind to write.
    basic_questions: Annotated[int, Field(ge=0, le=QUESTIONS_MAX)]
    inferential_questions: Annotated[int, Field(ge=0, le=QUESTIONS_MAX)]


class Misunderstanding(Message):
    explanation: NoteText
    summary_quote: Quote
    passage_quote: Quote


class Missing(Message):
    what: NoteText
    passage_quote: Quote


class AskedQuestion(Message):
    question: NoteText
    options: Annotated[list[NoteText], Field(min_length=OPTIONS, max_length=OPTIONS)]
    # The place of the right option, counted from 0.
    answer: Annotated[int, Field(ge=0, lt=OPTIONS)]
    passage_quote: Quote


class Checked(Message):
    """What a model writes of one reading session."""

    misunderstandings: Annotated[list[Misunderstanding], Field(max_length=FINDINGS_MAX)]
    missing: Annotated[list[Missing], Field(max_length=FINDINGS_MAX)]
    basic_questions: Annotated[list[AskedQuestion], Field(max_length=QUESTIONS_MAX)]
    inferential_questions: Annotated[list[AskedQuestion], Field(max_length=QUESTIONS_MAX)]


class AssessmentResponse(Checked):
    model_id: Annotated[str, Field(min_length=1)]
    rubric_version: Annotated[str, Field(min_length=1)]
