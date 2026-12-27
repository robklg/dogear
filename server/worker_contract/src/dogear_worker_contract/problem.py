"""The refusal of the assessment worker: a code, never text."""

from typing import Literal

from dogear_worker_contract.message import Message

# Every refusal that the worker produces itself. The code is the whole body.
type ProblemCode = Literal[
    "request_malformed",
    "path_unknown",
    "method_unsupported",
    "llm_provider_unavailable",
    "recogniser_unavailable",
    "page_reader_unavailable",
    "page_break_checker_unavailable",
    "story_note_writer_unavailable",
    "reteller_unavailable",
    "hard_word_finder_unavailable",
    "underline_finder_unavailable",
]


class Problem(Message):
    code: ProblemCode
