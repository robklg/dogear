"""The instructions and the format of the search for underlines on a photo.

The evaluation of `evals/` measures these, so a change comes with a new version
and a new measurement. The evaluation imports them from here. The request is one
message with the image first and `UNDERLINES` after it, without a system text.
"""

from typing import Literal

from pydantic import BaseModel

VERSION = "underlines-2"
DEFAULT_MODEL = "claude-sonnet-5-6"
EFFORT: Literal["low", "medium", "high"] = "low"
MAX_TOKENS = 4000
UNDERLINES = (
    "The image is a photo of one or two pages of a printed book. The child who reads it may have "
    "drawn a line under words that they do not know, mostly in pencil. List in words "
    "each word with such a line under it, exactly as printed, in reading order. Where one line "
    "runs under several words, list them together as one entry. Print breaks its lines, and a "
    "drawn line breaks with them: where the last word of a line of print and the first word of "
    "the next line both have such a line under them, they belong to one entry. Where a marked "
    "word is divided over two lines of the page, put its parts together without the hyphen. A "
    "line that belongs "
    "to the print is no such line: a rule, a border, a picture, underlined print. Neither is a "
    "shadow, a fold, a stain, or print of the other side that shows through the paper. Where you "
    "are not sure that somebody drew the line, leave the word out. Where nobody drew a line, give "
    "an empty list."
)


# The schema would carry a docstring to the model, so this class has none.
class UnderlineAnswer(BaseModel):
    words: list[str]
