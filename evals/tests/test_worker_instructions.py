"""What the worker asks a model is what the evaluation measured."""

import hashlib
import json
from typing import override

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient, transform_schema
from pydantic import BaseModel, Field

from dogear_worker import page_instructions, rubrics
from dogear_worker import rewording_instructions as rewording
from dogear_worker import second_look_instructions as second_look
from dogear_worker import underline_instructions as underlines
from dogear_worker.assessment import assess
from dogear_worker.check_format import Check, Question
from dogear_worker.page_break_instructions import DEFAULT_MODEL, EFFORT, MAX_TOKENS, PAGE_BREAK
from dogear_worker.ports import CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.providers.anthropic_assessor import AnthropicAssessor
from dogear_worker.providers.anthropic_page_reader import DEFAULT_PAGE_MODEL, AnthropicPageReader
from dogear_worker.story_note_instructions import STORY_NOTES, StoryNotes, language_name
from dogear_worker.story_notes import instructions_of, material_of
from dogear_worker_contract import story_notes as contract
from dogear_worker_contract.assessment import AssessmentRequest, AssessmentResponse
from evals import question_wording as wording
from evals.basic_questions import PASSAGES
from evals.cases import TEXTS, Language
from evals.memory_instructions import for_book, with_earlier, written
from evals.page_breaks import CHECKERS, BreakCase, request_of
from evals.page_variants import ORIENTATION, PRESENT
from evals.pages import View
from evals.pages import request_of as page_request
from evals.questions import NOTES_DIR, asking, load_cases
from evals.second_looks import CANDIDATES
from evals.second_looks import request_of as second_look_request
from evals.story_cases import STORIES
from evals.underlines import MODELS, Photo
from evals.underlines import request_of as underline_request

PASSAGE = "The crow held a piece of cheese."


@pytest.mark.parametrize("language", ["nl", "en", "fr"])
def test_the_worker_checks_a_page_break_as_the_checker_that_won(language: Language) -> None:
    (winner,) = (checker for checker in CHECKERS if checker.name == "sonnet, low")
    measured = request_of(winner, BreakCase("a place", language, "A fox", "came.", 0))

    assert measured is not None
    assert (measured.model, measured.effort) == (DEFAULT_MODEL, EFFORT)
    assert (measured.max_tokens, measured.instructions) == (
        MAX_TOKENS,
        PAGE_BREAK.format(book=language_name(language)),
    )


def test_for_a_passage_without_absent_pages_the_worker_asks_as_measured() -> None:
    earlier = contract.StoryNotes(
        events=[contract.StoryEvent(what="A fox came", why="it was hungry", quote="a fox")],
        characters=[contract.StoryCharacter(who="The fox", what="is sly", quote="sly")],
        open_questions=[contract.StoryQuestion(question="Who wins?", quote="wins")],
    )
    measured = StoryNotes.model_validate_json(earlier.model_dump_json())
    request = contract.StoryNotesRequest(
        language="en", passage=[PASSAGE], earlier=[earlier], absent_before=False
    )

    assert instructions_of(request) == for_book(STORY_NOTES, "en")
    assert material_of(request) == with_earlier([written(measured)], ("passage", PASSAGE))


@pytest.mark.parametrize("model", MODELS)
def test_the_search_for_underlines_asks_as_the_worker_does(model: str) -> None:
    photo = Photo(1, "image/jpeg", b"a photo", ("thimble",), ())

    measured = underline_request(model, photo)

    # One message with the photo and the text after it, and no system text.
    assert (measured.instructions, measured.content) == ("", underlines.UNDERLINES)
    assert (measured.image, measured.media_type) == (b"a photo", "image/jpeg")
    assert (measured.effort, measured.max_tokens, measured.answer) == (
        underlines.EFFORT,
        underlines.MAX_TOKENS,
        underlines.UnderlineAnswer,
    )
    assert underlines.DEFAULT_MODEL in MODELS


VIEW = View(1, 0, 0, "nl", (), b"a photo")
# The instructions of the page reader in the runs of `results.md`.
MEASURED = "f814904c25383b820784a4cba30847af64783f113028461325953c8ae548a9bb"


class PageSchema(BaseModel):
    title: str
    properties: dict[str, dict[str, object]]


class Schema(BaseModel):
    title: str
    defs: dict[str, PageSchema] = Field(alias="$defs")


def test_the_reading_of_pages_asks_as_the_worker_does() -> None:
    measured = page_request(PRESENT, VIEW)

    # One message with the photo and the text after it, and no system text.
    assert (measured.instructions, measured.content) == (
        "",
        page_instructions.instructions_for("nl"),
    )
    assert (measured.image, measured.media_type) == (b"a photo", "image/jpeg")
    assert (measured.model, measured.effort, measured.max_tokens, measured.answer) == (
        DEFAULT_PAGE_MODEL,
        page_instructions.EFFORT,
        page_instructions.MAX_TOKENS,
        page_instructions.Transcription,
    )


def test_the_present_instructions_are_those_that_were_measured() -> None:
    assert hashlib.sha256(PRESENT.instructions.encode()).hexdigest() == MEASURED


def test_the_question_for_the_orientation_adds_one_field_before_those_of_the_worker() -> None:
    added = Schema.model_validate(ORIENTATION.answer.model_json_schema())
    asked = Schema.model_validate(PRESENT.answer.model_json_schema())
    page, present = added.defs["TranscribedPage"], asked.defs["TranscribedPage"]
    fields = ["number", "text", "framing", "legibility"]
    assert (list(present.properties), list(page.properties)) == (fields, ["orientation", *fields])
    assert present.properties == {name: page.properties[name] for name in fields}
    assert (added.title, page.title) == (asked.title, present.title)


class Recorder(LlmProvider):
    """A provider of the worker that keeps what it is asked, and answers nothing."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> ProviderUnavailable:
        self.asked.append((instructions, material))
        return ProviderUnavailable()


async def test_the_worker_asks_for_questions_as_the_set_measures() -> None:
    for case in load_cases(TEXTS, STORIES, NOTES_DIR):
        provider = Recorder()

        _ = await assess(provider, case.request)

        measured = asking(case)
        assert provider.asked == [(measured.instructions, measured.content)]
        assert (measured.model, measured.effort, measured.max_tokens) == (
            rubrics.DEFAULT_MODEL,
            rubrics.EFFORT,
            rubrics.MAX_TOKENS,
        )


class Part(BaseModel):
    type: str
    text: str = ""


class Sent(BaseModel):
    role: str
    content: list[Part]


class Format(BaseModel):
    format: dict[str, object]
    effort: str


class SentRequest(BaseModel):
    model: str
    max_tokens: int
    system: str | None = None
    messages: list[Sent]
    output_config: Format


async def test_a_second_look_asks_as_the_worker_does() -> None:
    sent: list[SentRequest] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(SentRequest.model_validate_json(request.content))
        return httpx2.Response(500)

    model = CANDIDATES[0].model
    reader = AnthropicPageReader(
        api_key="test-key",
        http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answer)),
        second_look_model=model,
    )
    measured = second_look_request(CANDIDATES[0], "left", b"\xff\xd8\xff-a-photo")

    _ = await reader.look_again(b"\xff\xd8\xff-a-photo", "image/jpeg", "left")

    (asked,) = sent
    (message,) = asked.messages
    assert [part.type for part in message.content] == ["image", "text"]
    assert (message.content[1].text, asked.system) == (measured.content, None)
    assert measured.instructions == ""
    assert (asked.model, asked.max_tokens) == (measured.model, measured.max_tokens)
    assert asked.output_config.effort == second_look.EFFORT
    assert json.dumps(asked.output_config.format, sort_keys=True) == json.dumps(
        {"type": "json_schema", "schema": transform_schema(measured.answer)}, sort_keys=True
    )
    assert second_look.MODEL is None or (second_look.MODEL, second_look.EFFORT) in {
        (one.model, one.effort) for one in CANDIDATES
    }


def written_questions() -> CheckWritten:
    def question(number: int) -> Question:
        return Question(
            question=f"What happens in part {number}?",
            options=("This", "That", "Something else"),
            answer=number % 3,
            passage_quote="",
        )

    check = Check(
        misunderstandings=(),
        missing=(),
        basic_questions=tuple(question(number) for number in (1, 2, 3)),
        inferential_questions=tuple(question(number) for number in (4, 5)),
    )
    return CheckWritten(check, "model-a")


class Reworder(LlmProvider):
    """A provider of the worker that writes questions and keeps what a rewording is asked."""

    def __init__(self, written: CheckWritten) -> None:
        self.written: CheckWritten = written
        self.asked: list[tuple[str, str]] = []

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten:
        return self.written

    @override
    async def reword(self, instructions: str, material: str) -> ProviderUnavailable:
        self.asked.append((instructions, material))
        return ProviderUnavailable()


class SentText(BaseModel):
    role: str
    content: str


class SentRewording(BaseModel):
    model: str
    max_tokens: int
    system: str
    messages: list[SentText]
    output_config: Format


@pytest.mark.parametrize(
    "candidate", wording.CANDIDATES, ids=[one.name for one in wording.CANDIDATES]
)
async def test_a_rewording_asks_as_the_worker_does(candidate: wording.Candidate) -> None:
    sent: list[SentRewording] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(SentRewording.model_validate_json(request.content))
        return httpx2.Response(500)

    for case in wording.load_cases(PASSAGES, STORIES, TEXTS):
        provider = Reworder(written_questions())
        response = await assess(provider, case.request())
        assert isinstance(response, AssessmentResponse)
        measured = wording.rewording_request(candidate, wording.Written(case, 1, "ok", response))

        assert provider.asked == [(measured.instructions, measured.content)]
        assert (measured.model, measured.effort) == (candidate.model, candidate.effort)

        assessor = AnthropicAssessor(
            api_key="test-key",
            http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answer)),
            rewording_model=candidate.model,
        )
        _ = await assessor.reword(measured.instructions, measured.content)

        asked = sent.pop()
        assert (asked.system, asked.messages) == (
            measured.instructions,
            [SentText(role="user", content=measured.content)],
        )
        assert (asked.model, asked.max_tokens) == (measured.model, measured.max_tokens)
        assert asked.output_config.effort == rewording.EFFORT
        assert json.dumps(asked.output_config.format, sort_keys=True) == json.dumps(
            {"type": "json_schema", "schema": transform_schema(measured.answer)}, sort_keys=True
        )
    assert rewording.MODEL is None or (rewording.MODEL, rewording.EFFORT) in {
        (one.model, one.effort) for one in wording.CANDIDATES
    }
