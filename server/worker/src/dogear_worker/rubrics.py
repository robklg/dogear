"""The rubrics by which a model judges.

An assessment is stored with the version of its rubric, so a change to the
instructions of a rubric comes with a new version.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rubric:
    version: str
    instructions: str


SUMMARY_RUBRIC = Rubric(
    version="summary-1",
    instructions=(
        "A reader wrote the summary below after a reading session. "
        "Score from 0 to 100 how clearly it retells, in the reader's own words, "
        "what happened in the text that was read. Answer with the score only."
    ),
)
