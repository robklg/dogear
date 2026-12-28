"""The request for the assessment of one reading session, and the worker's response.

The request holds the passage, the summary, the notes of what was read before,
the ages that the questions are for, the words that the reader named and what a
dictionary says of them, and nothing else about the reader.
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
# The most unknown words of one reading session, and the longest of them.
ASKED_WORDS_MAX = 20
WORD_MAX_LENGTH = 60
# The longest text of what a dictionary says of one word.
ENTRY_MAX_LENGTH = 2000

type Word = Annotated[str, Field(min_length=1, max_length=WORD_MAX_LENGTH)]


def is_empty(
    words: list[str] | list[ExplainedWord] | list[DictionaryEntry] | list[GeneralWord],
) -> bool:
    """Whether a message leaves its words out, so it reads as before there were words."""
    return not words


class DictionaryEntry(Message):
    """What a dictionary says of one word of the request, in its own notation."""

    word: Word
    text: Annotated[str, Field(min_length=1, max_length=ENTRY_MAX_LENGTH)]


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
    # The words that the reader did not know, each to explain and to ask about.
    words: Annotated[list[Word], Field(max_length=ASKED_WORDS_MAX, exclude_if=is_empty)] = Field(
        default_factory=list
    )
    # The words that the passage does not hold, each to explain in general and to ask about.
    general_words: Annotated[list[Word], Field(max_length=ASKED_WORDS_MAX, exclude_if=is_empty)] = (
        Field(default_factory=list)
    )
    # What a dictionary says of some of the words of both lists.
    dictionary: Annotated[
        list[DictionaryEntry], Field(max_length=ASKED_WORDS_MAX, exclude_if=is_empty)
    ] = Field(default_factory=list)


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


class ExplainedWord(Message):
    """What a word of the request means in its sentence, and a question about it."""

    word: Word
    explanation: NoteText
    question: NoteText
    options: Annotated[list[NoteText], Field(min_length=OPTIONS, max_length=OPTIONS)]
    # The place of the right option, counted from 0.
    answer: Annotated[int, Field(ge=0, lt=OPTIONS)]
    passage_quote: Quote


class GeneralWord(Message):
    """What a word of the request usually means, and a question about it."""

    word: Word
    explanation: NoteText
    question: NoteText
    options: Annotated[list[NoteText], Field(min_length=OPTIONS, max_length=OPTIONS)]
    # The place of the right option, counted from 0.
    answer: Annotated[int, Field(ge=0, lt=OPTIONS)]


class Checked(Message):
    """What a model writes of one reading session."""

    misunderstandings: Annotated[list[Misunderstanding], Field(max_length=FINDINGS_MAX)]
    missing: Annotated[list[Missing], Field(max_length=FINDINGS_MAX)]
    basic_questions: Annotated[list[AskedQuestion], Field(max_length=QUESTIONS_MAX)]
    inferential_questions: Annotated[list[AskedQuestion], Field(max_length=QUESTIONS_MAX)]


class AssessmentResponse(Checked):
    words: Annotated[
        list[ExplainedWord], Field(max_length=ASKED_WORDS_MAX, exclude_if=is_empty)
    ] = Field(default_factory=list)
    general_words: Annotated[
        list[GeneralWord], Field(max_length=ASKED_WORDS_MAX, exclude_if=is_empty)
    ] = Field(default_factory=list)
    model_id: Annotated[str, Field(min_length=1)]
    rubric_version: Annotated[str, Field(min_length=1)]
