"""The rubric by which a model assesses a reading session.

An assessment is stored with the version of its rubric, so a change to the
instructions of a rubric comes with a new version. The check of a summary and
the questions were measured by the evaluation of `evals/`; the ages and the
absent pages are added to them.
"""

from typing import Literal

from dogear_worker.story_note_instructions import ABSENT, MATERIAL, language_name
from dogear_worker_contract.assessment import AssessmentRequest

VERSION = "assessment-1"
# Room for the thought on a passage of many pages.
MAX_TOKENS = 16_000
EFFORT: Literal["low", "medium", "high"] = "medium"
DEFAULT_MODEL = "claude-sonnet-5-6"

BOOK = "A child reads a book in {book}, one reading session at a time. "
SUMMARY_CHECK = (
    "The child wrote a summary of the passage of the last session, from memory, in {own}. Check "
    "the summary against the passage and against what happened before, where that is given.\n"
    "A misunderstanding is a statement of the summary that the story contradicts, or an event of "
    "this passage that the child made up. It is no misunderstanding when the child gives their "
    "own view of what a character feels or why somebody does something, and the story leaves "
    "room for it. Neither is a statement about an earlier part of the book of which you are given "
    "nothing: you cannot know it. The words of a child, with spelling mistakes, simplifications "
    "or another order, are not a misunderstanding.\n"
    "Missing is an event, or the reason why it matters, that is needed to understand the story "
    "and that the summary leaves out. A detail that is left out is not missing.\n"
    "Report nothing when there is nothing. In explanation, say what is wrong and what is true. "
    "summary_quote is copied literally from the summary, passage_quote from the passage; leave "
    "passage_quote empty when the passage holds nothing that the statement is about. Write "
    "explanation and what in {own}.\n"
)
NO_SUMMARY = (
    "The child wrote no summary of the passage of the last session, so report no "
    "misunderstanding and nothing missing.\n"
)
THREE_AFTER_SUMMARY = (
    "Then write exactly three multiple-choice questions that find out whether the child "
    "understood the passage. Ask first about what is wrong or missing, then about other things "
    "that are needed to follow the story."
)
THREE = (
    "Then write exactly three multiple-choice questions that find out whether the child "
    "understood what happens in the passage."
)
PER_FAULT = (
    "Then write one multiple-choice question for each thing that is wrong or missing, at most "
    "three and the most important first, that finds out whether the child understood it, and "
    "none when nothing is."
)
QUESTIONS = (
    " Each has three options, answer, which is the number of the right one counted from 0, and "
    "passage_quote, a quote of the passage that answers it, copied literally and never "
    "translated. Write each question and its options in {own}, in words that a child {ages} "
    "reads easily. "
)
ABSENT_PAGES = (
    f" Where the passage says {ABSENT}, pages of the book are missing. Nothing is known of them, "
    "so say and ask nothing about them, and take no statement of the child about them as a "
    "misunderstanding."
)


def ages_of(youngest: int, oldest: int | None) -> str:
    if oldest is None:
        return f"of {youngest} years or older"
    if youngest == 0:
        return f"of {oldest} years or younger"
    return f"of {youngest} to {oldest} years"


def instructions_for(request: AssessmentRequest) -> str:
    names = {
        "book": language_name(request.language),
        "own": language_name(request.own_language),
    }
    has_summary = request.summary is not None
    check = SUMMARY_CHECK if has_summary else NO_SUMMARY
    asked = PER_FAULT
    if request.three_questions:
        asked = THREE_AFTER_SUMMARY if has_summary else THREE
    ages = ages_of(request.youngest, request.oldest)
    written = (BOOK + check + asked + QUESTIONS).format(ages=ages, **names)
    absent = request.absent_before or len(request.passage) > 1
    return written + MATERIAL + (ABSENT_PAGES if absent else "")
