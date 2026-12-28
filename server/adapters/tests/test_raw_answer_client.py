"""The page reader, the underline finder and the assessor over HTTP, with their raw answers."""

import base64
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

import httpx
import pytest

from dogear_adapters.worker_client import (
    HttpAssessor,
    HttpPageReader,
    HttpRawAnswerModels,
    HttpUnderlineFinder,
)
from dogear_application.ports import (
    AssessmentRequest,
    Judgement,
    RawAnswer,
    ReadPages,
    StoryRequest,
    WithRawAnswers,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines, line_of

LOGGER = "dogear_adapters.worker_client"
PHOTO = Photo(b"\xff\xd8\xff\xe0 a page", "image/jpeg")
ENCODED = base64.b64encode(PHOTO.content).decode("ascii")
PART = "The crow was pleased by the flattery of the fox."
WRITTEN = "what the model wrote about the crow"
RAW = {
    "text": WRITTEN,
    "stop_reason": "end_turn",
    "model_id": "model-a",
    "instructions_version": "page-reading-1",
}
KEPT = RawAnswer(WRITTEN, "end_turn", "model-a", "page-reading-1")
PAGES = {
    "pages": [
        {"number": 12, "text": "A fox.", "framing": "whole", "legibility": "clear"},
    ],
    "model_id": "model-a",
}
ASSESSED: dict[str, object] = {
    "misunderstandings": [],
    "missing": [],
    "basic_questions": [],
    "inferential_questions": [],
    "words": [],
    "model_id": "model-a",
    "rubric_version": "assessment-3",
}
REQUEST = AssessmentRequest(
    story=StoryRequest(Language("en"), [PART], [], absent_before=False),
    summary=None,
    own=Language("nl"),
    youngest=9,
    oldest=11,
    basic_questions=3,
    inferential_questions=0,
)
LIMIT = timedelta(seconds=5)


def worker(
    respond: Callable[[httpx.Request], httpx.Response], sent: list[httpx.Request] | None = None
) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        return respond(request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handle), base_url="http://worker")


def answering(
    status: int, body: object, sent: list[httpx.Request] | None = None
) -> httpx.AsyncClient:
    return worker(lambda _: httpx.Response(status, json=body), sent)


def models(client: httpx.AsyncClient) -> HttpRawAnswerModels:
    return HttpRawAnswerModels(
        client, page_time_limit=LIMIT, underline_time_limit=LIMIT, assessment_time_limit=LIMIT
    )


type Ask = Callable[[HttpRawAnswerModels], Awaitable[WithRawAnswers[object]]]


async def read(asked: HttpRawAnswerModels) -> WithRawAnswers[object]:
    found = await asked.read_pages(PHOTO, Language("nl"))
    return WithRawAnswers(found.answer, found.raw_answers)


async def find(asked: HttpRawAnswerModels) -> WithRawAnswers[object]:
    found = await asked.find_underlines(PHOTO)
    return WithRawAnswers(found.answer, found.raw_answers)


async def assess(asked: HttpRawAnswerModels) -> WithRawAnswers[object]:
    found = await asked.assess(REQUEST)
    return WithRawAnswers(found.answer, found.raw_answers)


@pytest.mark.requirement("KEPT-003")
async def test_each_method_sends_the_message_of_the_present_adapter_to_the_second_path() -> None:
    sent: list[httpx.Request] = []
    plain = answering(503, {"code": "page_reader_unavailable"}, sent)
    _ = await HttpPageReader(plain, LIMIT).read(PHOTO, Language("nl"))
    _ = await HttpUnderlineFinder(plain, LIMIT).find(PHOTO)
    _ = await HttpAssessor(plain, LIMIT).assess(REQUEST)
    asked = models(plain)

    _ = await asked.read_pages(PHOTO, Language("nl"))
    _ = await asked.find_underlines(PHOTO)
    _ = await asked.assess(REQUEST)

    present, raw = sent[:3], sent[3:]
    assert [each.url.path for each in raw] == [
        f"{each.url.path}/with-raw-answers" for each in present
    ]
    assert [json.loads(each.content) for each in raw] == [
        json.loads(each.content) for each in present
    ]


@pytest.mark.requirement("KEPT-003")
async def test_pages_come_with_their_raw_answers() -> None:
    found = await read(models(answering(200, {"answer": PAGES, "raw_answers": [RAW, RAW]})))

    page = ReadPage(number=12, text="A fox.", framing="whole", legibility="clear")
    assert found == WithRawAnswers(ReadPages([page], "model-a"), (KEPT, KEPT))


@pytest.mark.requirement("KEPT-003")
async def test_underlines_and_an_assessment_come_with_their_raw_answers() -> None:
    words = {"words": ["flattery"], "model_id": "model-a", "instructions_version": "underlines-1"}

    found = await find(models(answering(200, {"answer": words, "raw_answers": [RAW]})))
    judged = await assess(models(answering(200, {"answer": ASSESSED, "raw_answers": [RAW]})))

    assert found == WithRawAnswers(["flattery"], (KEPT,))
    assert judged == WithRawAnswers(Judgement([], [], "model-a", "assessment-3"), (KEPT,))


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    ("ask", "problem", "code"),
    [
        (read, "page_reader_unavailable", "page_reading_unavailable"),
        (find, "underline_finder_unavailable", "underlines_unavailable"),
        (assess, "llm_provider_unavailable", "assessor_unavailable"),
    ],
)
async def test_a_refusal_comes_with_its_raw_answers(ask: Ask, problem: str, code: str) -> None:
    body = {"problem": {"code": problem}, "raw_answers": [RAW]}

    found = await ask(models(answering(503, body)))

    assert found == WithRawAnswers(Rejected(code), (KEPT,))


def plain_problem(_: httpx.Request) -> httpx.Response:
    return httpx.Response(503, json={"code": "llm_provider_unavailable"})


def without_the_path(_: httpx.Request) -> httpx.Response:
    return httpx.Response(404, json={"code": "path_unknown"})


def outside_the_contract(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"answer": {}, "raw_answers": []})


def late(_: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late")


def unreachable(_: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused")


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    "respond",
    [
        plain_problem,
        without_the_path,
        late,
        unreachable,
        outside_the_contract,
    ],
    ids=["plain problem", "without the path", "late", "unreachable", "outside the contract"],
)
@pytest.mark.parametrize(
    ("ask", "code"),
    [
        (read, "page_reading_unavailable"),
        (find, "underlines_unavailable"),
        (assess, "assessor_unavailable"),
    ],
)
async def test_without_raw_answers_the_rejection_of_the_present_adapter_is_given(
    ask: Ask, code: str, respond: Callable[[httpx.Request], httpx.Response]
) -> None:
    assert await ask(models(worker(respond))) == WithRawAnswers(Rejected(code), ())


@pytest.mark.requirement("PRIV-005")
async def test_no_log_line_holds_a_raw_answer_or_the_photo(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    refusal = {"problem": {"code": "page_reader_unavailable"}, "raw_answers": [RAW]}
    outside = {"answer": PAGES, "raw_answers": [{**RAW, "unknown": WRITTEN}]}

    for status, body in ((503, refusal), (200, outside), (422, refusal)):
        _ = await read(models(answering(status, body)))

    records = [record for record in caplog.records if record.name == LOGGER]
    assert [line_of(record)["level"] for record in records] == ["warning", "warning", "error"]
    assert line_of(records[0])["problem"] == "page_reader_unavailable"
    lines = "\n".join(JsonLines().format(record) for record in caplog.records)
    assert WRITTEN not in lines
    assert ENCODED not in lines
