"""The wordings that the evaluation of retellings compares, and what each asks.

`present` is `story-notes-1` and `retelling-1`. `retelling` keeps those notes
and asks for the retelling what the worker asks. `both` also asks for the notes
in the free wording.

This module alone takes the request, the material, the way the ages are told and
the version of the instructions from the worker. When the retelling of the
worker goes back to `retelling-1`, the candidate wording, its material, its
version and the way the ages are told move here from `dogear_worker.retelling`
and its instructions, and "asks word for word as the worker" then holds for the
present wording.
"""

from typing import Literal

from dogear_worker import retelling as worker_retelling
from dogear_worker.retelling_instructions import VERSION
from dogear_worker.story_note_instructions import MATERIAL, language_name
from dogear_worker.story_notes import material_of, note_lines, tagged
from dogear_worker_contract.retelling import RetellingRequest
from dogear_worker_contract.story_notes import StoryNotes, StoryNotesRequest

# `RETELLING` of `retelling-1`.
PRESENT_RETELLING = (
    "A child read a part of a book some time ago and now reads on. From the story notes of that "
    "part, remind the child what happened, so that they can follow the story again. Write in "
    "{language}, in three to five short sentences and in words a child knows, in the order in "
    "which it happened. Keep names as the notes give them. Tell only what the notes say, and give "
    "what a character believes as their belief. Do not speak about the child, do not ask a "
    "question, and do not guess what comes next. "
)
# `STORY_NOTES` of `story-notes-1`.
PRESENT_NOTES = (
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
FREE_NOTES = (
    "Somebody reads a book in {book}, one reading session at a time. Write notes on the passage of "
    "this session, so that somebody who has only the notes knows what it says, understands it and "
    "can follow the book from there. Decide what matters in this text, whatever kind of text it "
    "is, and note that. Write the notes in {book}.\n"
    "events: the steps by which the passage goes on, in its order. In what, what the passage tells "
    "there; in why, what that comes from or rests on, where the passage or an earlier note tells "
    "it. Leave why empty where nothing tells it. When a step answers an earlier open question, "
    "say so.\n"
    "characters: who somebody is to the others, what they want, feel, think, know or hide, and how "
    "that changes. Only what this passage adds.\n"
    "open_questions: what a reader now wonders and the book has not answered yet.\n"
    "A list for which this text has nothing stays empty. Give each note a quote, copied literally "
    "from the passage. Earlier notes, where given, tell what came before; do not repeat them. Say "
    "only what the text says, and give what somebody believes or claims as theirs. " + MATERIAL
)

# Of the instructions that the candidates ask for a retelling.
CANDIDATE_VERSION = VERSION

type Wording = Literal["present", "free"]
WORDINGS: tuple[Wording, ...] = ("present", "free")
NOTE_TEXTS: dict[Wording, str] = {"present": PRESENT_NOTES, "free": FREE_NOTES}
type Variant = Literal["present", "retelling", "both"]
VARIANTS: tuple[Variant, ...] = ("present", "retelling", "both")
NOTES_OF: dict[Variant, Wording] = {"present": "present", "retelling": "present", "both": "free"}


def notes_instructions(wording: Wording, language: str) -> str:
    """For a passage without absent pages, as the worker fills its wording."""
    return NOTE_TEXTS[wording].format(book=language_name(language))


def notes_material(language: str, passage: str) -> str:
    request = StoryNotesRequest(
        language=language, passage=[passage], earlier=[], absent_before=False
    )
    return material_of(request)


def candidate_request(
    language: str, notes: StoryNotes, ages: tuple[int, int | None]
) -> RetellingRequest:
    youngest, oldest = ages
    return RetellingRequest(language=language, notes=notes, youngest=youngest, oldest=oldest)


def retelling_asked(
    variant: Variant, language: str, notes: StoryNotes, ages: tuple[int, int | None]
) -> tuple[str, str]:
    """The instructions and the material of a retelling."""
    if variant == "present":
        instructions = PRESENT_RETELLING.format(language=language_name(language)) + MATERIAL
        return instructions, tagged("story_notes", "\n".join(note_lines(notes)))
    request = candidate_request(language, notes, ages)
    return worker_retelling.instructions_of(request), worker_retelling.material_of(request)


def judged_notes(language: str, notes: StoryNotes) -> str:
    """The notes as the judge reads them in every variant, so that no heading tells it."""
    request = candidate_request(language, notes, (0, None))
    return worker_retelling.material_of(request)
