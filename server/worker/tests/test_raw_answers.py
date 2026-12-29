"""The paths of the worker that answer with what the model returned, over HTTP."""

import asyncio
import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import override

import httpx
import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient

from dogear_logs.lines import JsonLines
from dogear_worker import rubrics, underline_instructions
from dogear_worker.app import add_word_finders, build_app
from dogear_worker.assessment import assess
from dogear_worker.check_format import Check
from dogear_worker.page_instructions import VERSION as PAGE_VERSION
from dogear_worker.page_reading import read_pages
from dogear_worker.ports import (
    BrokenOutput,
    CheckWritten,
    LlmProvider,
    LookedAgain,
    PageRead,
    PageReader,
    PagesRead,
    ProviderUnavailable,
    QuestionsReworded,
    UnderlineFinder,
    WordsFound,
)
from dogear_worker.providers.anthropic_page_reader import AnthropicPageReader
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_hard_word_finder import FixedHardWordFinder
from dogear_worker.providers.fixed_page_reader import FIXED_PAGES, FixedPageReader
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.fixed_underline_finder import FixedUnderlineFinder
from dogear_worker.raw_answers import RawAnswers, RecordingPageReader, RecordingProvider
from dogear_worker.rewording_instructions import RewordedQuestion
from dogear_worker.second_look_instructions import PagePlace
from dogear_worker_contract.assessment import (
    ASSESSMENT_PATH,
    AssessmentRequest,
    AssessmentResponse,
)
from dogear_worker_contract.page_reading import (
    PAGE_READING_PATH,
    PageReadingRequest,
    PageReadingResponse,
)
from dogear_worker_contract.problem import Problem
from dogear_worker_contract.raw_answer import (
    ASSESSMENT_RAW_PATH,
    PAGE_READING_RAW_PATH,
    UNDERLINES_RAW_PATH,
    RawAnswer,
    RefusedWithRawAnswers,
    WithRawAnswers,
)
from dogear_worker_contract.underlines import (
    UNDERLINES_PATH,
    UnderlinesRequest,
    UnderlinesResponse,
)

PHOTO = base64.b64encode(b"\xff\xd8\xff-photo").decode()
PAGE_BODY = PageReadingRequest(
    photo=PHOTO, media_type="image/jpeg", language="en"
).model_dump_json()
UNDERLINE_BODY = UnderlinesRequest(photo=PHOTO, media_type="image/jpeg").model_dump_json()
ASSESSMENT_BODY = AssessmentRequest(
    language="en",
    passage=["The fox sat by the river."],
    earlier=[],
    absent_before=False,
    summary="A fox sits.",
    own_language="nl",
    youngest=9,
    oldest=11,
    basic_questions=1,
    inferential_questions=0,
).model_dump_json()
SENTENCE = "a sentence of the book"


def raw(text: str) -> RawAnswer:
    return RawAnswer(
        text=text, stop_reason="end_turn", model_id="model-a", instructions_version="version-1"
    )


FIRST = raw(f"first: {SENTENCE}")
SECOND = raw(f"second: {SENTENCE}")
BROKEN_FIRST = BrokenOutput(("output: the JSON of the format",), raw=FIRST)
BROKEN_SECOND = BrokenOutput(("output: the JSON of the format",), raw=SECOND)


async def never() -> ProviderUnavailable:
    _ = await asyncio.Event().wait()
    return ProviderUnavailable()


@dataclass
class ScriptedReader(PageReader):
    """Gives its answers in their order, and none where they have run out."""

    answers: list[PagesRead | BrokenOutput | ProviderUnavailable]

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return self.answers.pop(0) if self.answers else await never()


@dataclass
class ScriptedProvider(LlmProvider):
    answers: list[CheckWritten | BrokenOutput | ProviderUnavailable]

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        return self.answers.pop(0) if self.answers else await never()


@dataclass
class ScriptedFinder(UnderlineFinder):
    answer: WordsFound | BrokenOutput | ProviderUnavailable

    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return self.answer


async def post(
    path: str,
    body: str,
    *,
    reader: PageReader | None = None,
    provider: LlmProvider | None = None,
    finder: UnderlineFinder | None = None,
) -> httpx.Response:
    app = add_word_finders(
        build_app(provider or FixedProvider(), FixedRecogniser(), reader or FixedPageReader()),
        FixedHardWordFinder(),
        finder or FixedUnderlineFinder(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as client:
        return await client.post(path, content=body, headers={"content-type": "application/json"})


def refusal(response: httpx.Response) -> RefusedWithRawAnswers:
    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    return RefusedWithRawAnswers.model_validate_json(response.content)


@pytest.mark.requirement("KEPT-003")
async def test_a_page_reading_comes_with_what_the_model_returned() -> None:
    plain = await post(PAGE_READING_PATH, PAGE_BODY)

    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY)

    assert response.status_code == httpx.codes.OK
    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    assert answer.answer.model_dump(mode="json") == plain.json()
    (given,) = answer.raw_answers
    assert (given.stop_reason, given.model_id, given.instructions_version) == (
        "end_turn",
        "fixed",
        PAGE_VERSION,
    )
    assert PAGE_VERSION == "page-reading-1"
    assert FIXED_PAGES.pages[0].text in given.text


@pytest.mark.requirement("KEPT-003")
async def test_the_underlines_come_with_what_the_model_returned() -> None:
    plain = await post(UNDERLINES_PATH, UNDERLINE_BODY)

    response = await post(UNDERLINES_RAW_PATH, UNDERLINE_BODY)

    assert response.status_code == httpx.codes.OK
    answer = WithRawAnswers[UnderlinesResponse].model_validate_json(response.content)
    assert answer.answer.model_dump(mode="json") == plain.json()
    (given,) = answer.raw_answers
    assert given == RawAnswer(
        text=json.dumps({"words": answer.answer.words}),
        stop_reason="end_turn",
        model_id="fixed",
        instructions_version=underline_instructions.VERSION,
    )


@pytest.mark.requirement("KEPT-003")
async def test_an_assessment_comes_with_what_the_model_returned() -> None:
    plain = await post(ASSESSMENT_PATH, ASSESSMENT_BODY)

    response = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY)

    assert response.status_code == httpx.codes.OK
    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.answer.model_dump(mode="json") == plain.json()
    (given,) = answer.raw_answers
    written = Check.model_validate_json(given.text)
    assert [each.question for each in written.basic_questions] == [
        each.question for each in answer.answer.basic_questions
    ]
    assert (given.stop_reason, given.model_id, given.instructions_version) == (
        "end_turn",
        "fixed",
        rubrics.VERSION,
    )


@pytest.mark.requirement("KEPT-003")
async def test_each_attempt_of_a_page_reading_gives_its_raw_answer_in_order() -> None:
    reader = ScriptedReader([BROKEN_FIRST, replace(FIXED_PAGES, raw=SECOND)])

    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY, reader=reader)

    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST, SECOND]


@pytest.mark.requirement("KEPT-003")
async def test_each_attempt_of_an_assessment_gives_its_raw_answer_in_order() -> None:
    good = await FixedProvider().check(
        AssessmentRequest.model_validate_json(ASSESSMENT_BODY), "", ""
    )
    assert isinstance(good, CheckWritten)
    provider = ScriptedProvider([BROKEN_FIRST, replace(good, raw=SECOND)])

    response = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=provider)

    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST, SECOND]


@pytest.mark.requirement("KEPT-003")
@pytest.mark.requirement("ASM-011")
async def test_two_broken_page_readings_are_refused_with_both_raw_answers() -> None:
    reader = ScriptedReader([BROKEN_FIRST, BROKEN_SECOND])

    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY, reader=reader)

    assert refusal(response) == RefusedWithRawAnswers(
        problem=Problem(code="page_reader_unavailable"), raw_answers=[FIRST, SECOND]
    )


@pytest.mark.requirement("KEPT-003")
async def test_two_broken_assessments_are_refused_with_both_raw_answers() -> None:
    provider = ScriptedProvider([BROKEN_FIRST, BROKEN_SECOND])

    response = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=provider)

    assert refusal(response) == RefusedWithRawAnswers(
        problem=Problem(code="llm_provider_unavailable"), raw_answers=[FIRST, SECOND]
    )


@pytest.mark.requirement("KEPT-003")
async def test_broken_underlines_are_refused_with_their_raw_answer() -> None:
    finder = ScriptedFinder(BROKEN_FIRST)

    response = await post(UNDERLINES_RAW_PATH, UNDERLINE_BODY, finder=finder)

    assert refusal(response) == RefusedWithRawAnswers(
        problem=Problem(code="underline_finder_unavailable"), raw_answers=[FIRST]
    )


@pytest.mark.requirement("KEPT-003")
async def test_a_page_reading_that_runs_out_of_time_keeps_the_earlier_raw_answer() -> None:
    raw_answers = RawAnswers()

    reader = RecordingPageReader(ScriptedReader([BROKEN_FIRST]), raw_answers)

    answer = await read_pages(reader, b"photo", "image/jpeg", "en", time_limit=0.05)

    assert answer == ProviderUnavailable()
    assert raw_answers.taken == [FIRST]


@pytest.mark.requirement("KEPT-003")
async def test_an_assessment_that_runs_out_of_time_keeps_the_earlier_raw_answer() -> None:
    raw_answers = RawAnswers()

    provider = RecordingProvider(ScriptedProvider([BROKEN_FIRST]), raw_answers)
    request = AssessmentRequest.model_validate_json(ASSESSMENT_BODY)

    answer = await assess(provider, request, time_limit=0.05)

    assert answer == ProviderUnavailable()
    assert raw_answers.taken == [FIRST]


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    ("path", "body", "code"),
    [
        (PAGE_READING_RAW_PATH, PAGE_BODY, "page_reader_unavailable"),
        (UNDERLINES_RAW_PATH, UNDERLINE_BODY, "underline_finder_unavailable"),
        (ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, "llm_provider_unavailable"),
    ],
    ids=["pages", "underlines", "assessment"],
)
async def test_an_outage_gives_the_problem_and_no_raw_answer(
    path: str, body: str, code: str
) -> None:
    response = await post(
        path,
        body,
        reader=ScriptedReader([ProviderUnavailable()]),
        provider=ScriptedProvider([ProviderUnavailable()]),
        finder=ScriptedFinder(ProviderUnavailable()),
    )

    assert response.json() == {"problem": {"code": code}, "raw_answers": []}
    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE


@pytest.mark.requirement("ASM-011")
@pytest.mark.parametrize(
    ("path", "body"),
    [
        (PAGE_READING_RAW_PATH, "{}"),
        (UNDERLINES_RAW_PATH, "{}"),
        (ASSESSMENT_RAW_PATH, "{}"),
        (PAGE_READING_RAW_PATH, PAGE_BODY.replace(PHOTO, "no base64!")),
        (UNDERLINES_RAW_PATH, UNDERLINE_BODY.replace(PHOTO, "no base64!")),
    ],
)
async def test_a_malformed_request_gets_the_plain_problem(path: str, body: str) -> None:
    response = await post(path, body)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.requirement("ASM-011")
@pytest.mark.parametrize(
    ("path", "body"),
    [
        (PAGE_READING_PATH, PAGE_BODY),
        (UNDERLINES_PATH, UNDERLINE_BODY),
        (ASSESSMENT_PATH, ASSESSMENT_BODY),
    ],
    ids=["pages", "underlines", "assessment"],
)
async def test_the_present_paths_answer_without_raw_answers(path: str, body: str) -> None:
    success = await post(path, body)
    refused = await post(
        path,
        body,
        reader=ScriptedReader([BROKEN_FIRST, BROKEN_SECOND]),
        provider=ScriptedProvider([BROKEN_FIRST, BROKEN_SECOND]),
        finder=ScriptedFinder(BROKEN_FIRST),
    )

    assert success.status_code == httpx.codes.OK
    assert "raw_answers" not in success.json()
    assert SENTENCE not in success.text
    assert refused.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert Problem.model_validate_json(refused.content)


@pytest.mark.requirement("PRIV-005")
@pytest.mark.parametrize(
    ("path", "body"),
    [
        (PAGE_READING_RAW_PATH, PAGE_BODY),
        (UNDERLINES_RAW_PATH, UNDERLINE_BODY),
        (ASSESSMENT_RAW_PATH, ASSESSMENT_BODY),
    ],
    ids=["pages", "underlines", "assessment"],
)
async def test_no_log_line_holds_the_text_of_a_raw_answer(
    path: str, body: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("DEBUG"):
        _ = await post(
            path,
            body,
            reader=ScriptedReader([BROKEN_FIRST, BROKEN_SECOND]),
            provider=ScriptedProvider([BROKEN_FIRST, BROKEN_SECOND]),
            finder=ScriptedFinder(BROKEN_FIRST),
        )

    assert caplog.records
    for record in caplog.records:
        assert SENTENCE not in JsonLines().format(record) + record.getMessage()


LOOK_VERSION = "second-look-1"


def marked(*framings: str) -> PagesRead:
    pages = [
        PageRead(number=number, text=SENTENCE, framing=framing, legibility="clear")
        for number, framing in enumerate(framings, start=1)
    ]
    return PagesRead(pages=pages, model_id="model-a", raw=FIRST)


def look_raw(place: PagePlace) -> RawAnswer:
    return RawAnswer(
        text=f"{place}: {SENTENCE}",
        stop_reason="end_turn",
        model_id="model-b",
        instructions_version=LOOK_VERSION,
    )


@dataclass
class LookingReader(ScriptedReader):
    """Looks again by the place. A missing place never answers."""

    looks: dict[PagePlace, LookedAgain | BrokenOutput | ProviderUnavailable]

    @override
    async def look_again(
        self, content: bytes, media_type: str, place: PagePlace
    ) -> LookedAgain | BrokenOutput | ProviderUnavailable:
        look = self.looks.get(place)
        return await never() if look is None else look


def served_by_anthropic(reading: str, looks: dict[str, str]) -> AnthropicPageReader:
    """The Anthropic page reader with a second look, which answers by the place asked."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked = request.content.decode()
        text = next(
            (look for place, look in looks.items() if f"Give '{place}' as the page" in asked),
            reading,
        )
        body = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "model-served",
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10},
        }
        return httpx2.Response(200, json=body)

    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))
    return AnthropicPageReader(
        api_key="test-key", http_client=client, second_look_model="model-looking"
    )


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    "places", [("only",), ("left", "right")], ids=["one marked page", "two marked pages"]
)
async def test_each_second_look_gives_its_raw_answer_after_that_of_the_reading(
    places: tuple[str, ...],
) -> None:
    page = {"number": 1, "text": SENTENCE, "framing": "clipped", "legibility": "clear"}
    reading = json.dumps({"pages": [page for _ in places]})
    edges = dict.fromkeys(("top", "right", "bottom", "left"), "clear")
    looks = {place: json.dumps({"page": place, **edges}) for place in places}

    response = await post(
        PAGE_READING_RAW_PATH, PAGE_BODY, reader=served_by_anthropic(reading, looks)
    )

    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    first, *rest = [(each.text, each.instructions_version) for each in answer.raw_answers]
    assert first == (reading, PAGE_VERSION)
    # The second looks run together, so either can answer first.
    assert sorted(rest) == sorted((look, LOOK_VERSION) for look in looks.values())
    assert [each.framing for each in answer.answer.pages] == ["whole" for _ in places]


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    "look",
    [
        BrokenOutput(("output: the JSON of the format",), raw=look_raw("only")),
        ProviderUnavailable(raw=look_raw("only")),
    ],
    ids=["broken", "refused"],
)
async def test_an_unusable_second_look_still_gives_its_raw_answer_and_the_pages(
    look: BrokenOutput | ProviderUnavailable,
) -> None:
    reader = LookingReader([marked("clipped")], {"only": look})

    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY, reader=reader)

    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST, look_raw("only")]
    assert [each.framing for each in answer.answer.pages] == ["clipped"]


@pytest.mark.requirement("KEPT-003")
async def test_a_second_look_that_runs_out_of_time_leaves_the_raw_answer_of_the_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("dogear_worker.page_reading.SECOND_LOOK_SECONDS", 0.01)
    reader = LookingReader([marked("clipped")], {})

    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY, reader=reader)

    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST]
    assert [each.framing for each in answer.answer.pages] == ["clipped"]


@pytest.mark.requirement("KEPT-003")
async def test_both_paths_answer_the_same_pages_after_a_second_look() -> None:
    def reader() -> LookingReader:
        return LookingReader([marked("clipped")], {"only": LookedAgain(is_whole=True)})

    plain = await post(PAGE_READING_PATH, PAGE_BODY, reader=reader())
    response = await post(PAGE_READING_RAW_PATH, PAGE_BODY, reader=reader())

    answer = WithRawAnswers[PageReadingResponse].model_validate_json(response.content)
    assert answer.answer.model_dump(mode="json") == plain.json()
    assert [each.framing for each in answer.answer.pages] == ["whole"]


REWORDING_RAW = RawAnswer(
    text=f"reworded: {SENTENCE}",
    stop_reason="end_turn",
    model_id="model-b",
    instructions_version="rewording-1",
)
REWORDED = "Who sat there, by the water?"

type Rewording = QuestionsReworded | BrokenOutput | ProviderUnavailable


@dataclass
class RewordingProvider(ScriptedProvider):
    """Rewords as given. Without a rewording it never answers."""

    rewording: Rewording | None

    @override
    async def reword(self, instructions: str, material: str) -> Rewording:
        return await never() if self.rewording is None else self.rewording


async def rewording_provider(rewording: Rewording | None) -> RewordingProvider:
    """A provider whose one attempt gives the fixed questions with the raw answer `FIRST`."""
    good = await FixedProvider().check(
        AssessmentRequest.model_validate_json(ASSESSMENT_BODY), "", ""
    )
    assert isinstance(good, CheckWritten)
    return RewordingProvider([replace(good, raw=FIRST)], rewording)


def reworded(raw_answer: RawAnswer | None = REWORDING_RAW) -> QuestionsReworded:
    item = RewordedQuestion(number=1, question=REWORDED, options=("a", "b", "c"))
    return QuestionsReworded(items=(item,), raw=raw_answer)


def basic_questions(response: httpx.Response) -> list[str]:
    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    return [each.question for each in answer.answer.basic_questions]


@pytest.mark.requirement("KEPT-003")
async def test_a_rewording_gives_its_raw_answer_after_those_of_the_attempts() -> None:
    provider = await rewording_provider(reworded())

    response = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=provider)

    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST, REWORDING_RAW]
    assert basic_questions(response) == [REWORDED]


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    "rewording",
    [
        BrokenOutput(("output: the JSON of the format",), raw=REWORDING_RAW),
        ProviderUnavailable(raw=REWORDING_RAW),
    ],
    ids=["broken", "refused"],
)
async def test_an_unusable_rewording_still_gives_its_raw_answer_and_the_questions(
    rewording: BrokenOutput | ProviderUnavailable,
) -> None:
    plain = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY)

    response = await post(
        ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=await rewording_provider(rewording)
    )

    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST, REWORDING_RAW]
    assert basic_questions(response) == basic_questions(plain)


@pytest.mark.requirement("KEPT-003")
async def test_a_rewording_that_runs_out_of_time_leaves_the_raw_answers_of_the_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("dogear_worker.assessment.REWORDING_SECONDS", 0.01)
    plain = await post(ASSESSMENT_RAW_PATH, ASSESSMENT_BODY)

    response = await post(
        ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=await rewording_provider(None)
    )

    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.raw_answers == [FIRST]
    assert basic_questions(response) == basic_questions(plain)


@pytest.mark.requirement("KEPT-003")
async def test_both_paths_answer_the_same_questions_after_a_rewording() -> None:
    plain = await post(
        ASSESSMENT_PATH, ASSESSMENT_BODY, provider=await rewording_provider(reworded())
    )
    response = await post(
        ASSESSMENT_RAW_PATH, ASSESSMENT_BODY, provider=await rewording_provider(reworded())
    )

    answer = WithRawAnswers[AssessmentResponse].model_validate_json(response.content)
    assert answer.answer.model_dump(mode="json") == plain.json()
    assert basic_questions(response) == [REWORDED]
    assert answer.answer.rubric_version == "assessment-6+rewording-1"


def test_the_text_of_an_output_holds_no_raw_answer() -> None:
    outputs = (BROKEN_FIRST, replace(FIXED_PAGES, raw=FIRST), ProviderUnavailable(raw=FIRST))

    assert all("first:" not in repr(output) for output in outputs)
    assert ProviderUnavailable(raw=FIRST) == ProviderUnavailable()
