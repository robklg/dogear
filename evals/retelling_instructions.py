"""The instructions and the format of the judge of a retelling.

It gets neither the variant, nor the kind of text, the tier, the version or the
name of the case.
"""

from dogear_worker.story_note_instructions import MATERIAL
from dogear_worker.story_notes import tagged
from evals.cases import Record
from evals.models import JUDGE, Request

JUDGE_TOKENS = 3000

JUDGE_RETELLING = (
    "Somebody read a passage of a book some time ago and now reads on. The text is to bring the "
    "passage back to them first. The reader says who that is. The key tells what a reader who "
    "followed the passage remembers. The text was written from the notes alone.\n"
    "because: one sentence that says what decided the judgement.\n"
    "main is true when the text gives what the passage comes down to by the key, so that this "
    "reader knows again what they read. A part of the key that is left out does not matter where "
    "the rest brings the passage back.\n"
    "connected is true when the text holds together as the key does. Where in the key one thing "
    "rests on, follows from or speaks against another, the text makes that clear. It is false "
    "when the text gives such things as a row, one after another, as if they only came after each "
    "other. Where in the key things do come after each other, telling them in that order is "
    "right. Judge connected on what the text gives, also where main is false: a part of the key "
    "that the text leaves out, with what it rests on, does not count against it.\n"
    "suits is true when the words, the sentences and the tone suit this reader. It is false when "
    "the reader would find the text hard, and false when it speaks to them as to somebody who "
    "needs simpler words than they do.\n"
    "adds is true when the text states something that the notes do not say. " + MATERIAL
)


class Judged(Record):
    because: str
    main: bool
    connected: bool
    suits: bool
    adds: bool

    @property
    def fits(self) -> bool:
        return self.main and self.connected and self.suits


def judged_content(reader: str, key: str, notes_material: str, text: str) -> str:
    """`notes_material` carries its own tag."""
    return "\n\n".join(
        (tagged("reader", reader), tagged("key", key), notes_material, tagged("text", text))
    )


def judging(content: str) -> Request:
    return Request(JUDGE, "low", JUDGE_RETELLING, content, Judged, JUDGE_TOKENS)
