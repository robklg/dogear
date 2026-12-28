"""What the evaluation of pages asks: three variants of the instructions and the format.

`present` is what the worker asks, `orientation` also asks at which edge of the
photo the top of a page lies, and `framing` is `orientation` with a candidate
for the wording about the framing.
"""

from dataclasses import dataclass

from pydantic import BaseModel

from dogear_worker import page_instructions as worker
from evals import page_orientation

CANDIDATE_FRAMING = (
    "Only the edge of the photo cuts a page: things around the book, and a stand, a clip or a "
    "finger that lies over a margin and covers no word, leave a page whole. A word that such a "
    "thing covers is a matter of legibility. "
)


@dataclass(frozen=True)
class Variant:
    name: str
    # The language of the book is filled in.
    instructions: str
    answer: type[BaseModel]

    def asked(self, language: str) -> str:
        return self.instructions.format(language=language)


def joined(*parts: str) -> str:
    return "".join(parts)


PRESENT = Variant(
    "present",
    joined(worker.OPENING, worker.TRANSCRIPTION, worker.FRAMING, worker.LEGIBILITY),
    worker.Transcription,
)
ORIENTATION = Variant(
    "orientation",
    joined(
        worker.OPENING,
        page_orientation.ORIENTATION,
        worker.TRANSCRIPTION,
        worker.FRAMING,
        worker.LEGIBILITY,
    ),
    page_orientation.Transcription,
)
FRAMING = Variant(
    "framing",
    joined(
        worker.OPENING,
        page_orientation.ORIENTATION,
        worker.TRANSCRIPTION,
        worker.FRAMING,
        CANDIDATE_FRAMING,
        worker.LEGIBILITY,
    ),
    page_orientation.Transcription,
)
VARIANTS = (PRESENT, ORIENTATION, FRAMING)
