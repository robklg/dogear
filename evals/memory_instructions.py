"""The instructions and formats of the evaluation of memory.

The check and the questions get the same instructions with each memory, so that
only the memory differs.
"""

from collections.abc import Iterator, Sequence
from typing import Literal

from evals.cases import Language, Record
from evals.instructions import LANGUAGE_NAMES, MATERIAL, Notes, points, tagged


class Event(Record):
    what: str
    # Empty where the text does not tell it.
    why: str
    quote: str


class Character(Record):
    who: str
    what: str
    quote: str


class OpenQuestion(Record):
    question: str
    quote: str


class StoryNotes(Record):
    events: tuple[Event, ...]
    characters: tuple[Character, ...]
    open_questions: tuple[OpenQuestion, ...]


class StoryMisunderstanding(Record):
    explanation: str
    summary_quote: str


class StoryMissing(Record):
    what: str


class StoryCheck(Record):
    misunderstandings: tuple[StoryMisunderstanding, ...]
    missing: tuple[StoryMissing, ...]


class QuizQuestion(Record):
    question: str
    answer: str


class Quiz(Record):
    questions: tuple[QuizQuestion, ...]


class Rating(Record):
    number: int
    asks_for: Literal["reason", "feeling", "link", "fact"]
    supported: bool


class Ratings(Record):
    ratings: tuple[Rating, ...]


STORY_NOTES = (
    "A child reads a book in {book}, one reading session at a time. Write story notes on the "
    "passage of this session, so that somebody who has only the notes can follow the story and "
    "understand it. Write them in {book}.\n"
    "Events: what happened, in the order told, and why, where the passage or an earlier note "
    "tells the reason; leave why empty where nothing tells it. When an event answers an earlier "
    "open question, say so.\n"
    "Characters: who somebody is to the others, what they want, feel, know or hide, and how that "
    "changes. Only what this passage adds.\n"
    "Open questions: what a reader now wonders and the story has not answered yet.\n"
    "Give each note a quote, copied literally from the passage. In an informative text the last "
    "two may stay empty. Earlier story notes, where given, tell what happened before; do not "
    "repeat them. Say only what the text says, and give what a character believes as their "
    "belief. " + MATERIAL
)

STORY_CHECK = (
    "A child reads a book in {book}, one reading session at a time. The child wrote a summary of "
    "the passage of the last session, from memory, in {own}. Check the summary against the "
    "passage and against what happened before, where that is given.\n"
    "A misunderstanding is a statement of the summary that the story contradicts, or an event of "
    "this passage that the child made up. It is no misunderstanding when the child gives their "
    "own view of what a character feels or why somebody does something, and the story leaves "
    "room for it. Neither is a statement about an earlier part of the book of which you are given "
    "nothing: you cannot know it. The words of a child, with spelling mistakes, simplifications "
    "or another order, are not a misunderstanding.\n"
    "Missing is an event, or the reason why it matters, that is needed to understand the story "
    "and that the summary leaves out. A detail that is left out is not missing.\n"
    "Report nothing when there is nothing. In explanation, say what is wrong and what is true. "
    "summary_quote is copied literally from the summary. Write explanation and what in {own}. "
    f"{MATERIAL}"
)

QUIZ = (
    "A child reads a book in {book}, one reading session at a time, and has just read the passage "
    "that follows. Write three questions, in {book}, that find out whether the child understands "
    "the story so far. Give each one its answer, in one or two sentences. Use the passage and "
    "what happened before, where that is given. " + MATERIAL
)

FINDS = (
    "A checker compared a child's summary with a story. A is one remark of the checker, B is the "
    "known fault of the summary. Answer yes when the remark names that fault: it says that the "
    "same statement is wrong because the truth of B is so, or that the same thing is left out. "
    "The remark may use other words or another language and may tell more or less detail. Answer "
    "no when it is about something else, or says only that the text does not tell it. " + MATERIAL
)

JUDGE_QUIZ = (
    "A whole story follows, and numbered questions on it, each with the answer that its writer "
    "gave. For each number say what the question asks for: a reason (why something happens or "
    "somebody acts), a feeling (what somebody feels or how that changes), a link (how something "
    "is connected with another part of the story), or only a fact. Then say whether the story "
    "supports the answer. " + MATERIAL
)


def for_book(instructions: str, book: Language) -> str:
    return instructions.format(book=LANGUAGE_NAMES[book])


def check_instructions(book: Language, own: Language) -> str:
    return STORY_CHECK.format(book=LANGUAGE_NAMES[book], own=LANGUAGE_NAMES[own])


def _story_note_lines(notes: StoryNotes) -> Iterator[str]:
    if notes.events:
        yield "Events:"
        yield from (
            f"- {event.what}" + (f" (why: {event.why})" if event.why else "")
            for event in notes.events
        )
    if notes.characters:
        yield "Characters:"
        yield from (f"- {one.who}: {one.what}" for one in notes.characters)
    if notes.open_questions:
        yield "Open questions:"
        yield from (f"- {one.question}" for one in notes.open_questions)


def written(notes: Notes | StoryNotes) -> str:
    """The notes of one reading session as a model and a person read them."""
    return points(notes) if isinstance(notes, Notes) else "\n".join(_story_note_lines(notes))


def by_session(parts: Sequence[str]) -> str:
    return "\n\n".join(
        f"Reading session {number}\n{part}" for number, part in enumerate(parts, start=1)
    )


def with_earlier(earlier: Sequence[str], *rest: tuple[str, str]) -> str:
    """The material of a request; nothing is said of earlier reading sessions without a memory."""
    parts = [("what_happened_before", by_session(earlier))] if earlier else []
    return "\n\n".join(tagged(tag, text) for tag, text in [*parts, *rest])


def quiz_content(sessions: Sequence[str], quiz: Quiz) -> str:
    numbered = "\n".join(
        f"{number}. {one.question}\nAnswer: {one.answer}"
        for number, one in enumerate(quiz.questions, start=1)
    )
    return f"{tagged('story', by_session(sessions))}\n\n{tagged('questions', numbered)}"
