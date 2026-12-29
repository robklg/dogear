"""The Anthropic assessor, on a mock transport of the SDK's HTTP client."""

import json

import httpx2
import pytest
from anthropic import DefaultAsyncHttpxClient, transform_schema
from pydantic import BaseModel, Field

from dogear_logs.lines import JsonLines
from dogear_worker import rewording_instructions as rewording
from dogear_worker import rubrics
from dogear_worker.assessment import assess
from dogear_worker.ports import BrokenOutput, CheckWritten, ProviderUnavailable, QuestionsReworded
from dogear_worker.providers.anthropic_assessor import AnthropicAssessor
from dogear_worker.rewording_instructions import RewordedQuestion
from dogear_worker_contract.assessment import AssessmentRequest
from dogear_worker_contract.raw_answer import RAW_ANSWER_MAX_LENGTH, RawAnswer

SENTENCE = "The crow was pleased by the flattery."
ANSWER = json.dumps(
    {
        "misunderstandings": [],
        "missing": [],
        "basic_questions": [],
        "inferential_questions": [],
    }
)
REQUEST = AssessmentRequest(
    language="en",
    passage=[SENTENCE],
    earlier=[],
    absent_before=False,
    summary=None,
    own_language="nl",
    youngest=9,
    oldest=11,
    basic_questions=0,
    inferential_questions=0,
)


def message(text: str, stop_reason: str = "end_turn") -> httpx2.Response:
    body = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "model-served",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 10},
    }
    return httpx2.Response(200, json=body)


def assessor_answered_by(response: httpx2.Response) -> AnthropicAssessor:
    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(lambda _: response))
    return AnthropicAssessor(api_key="test-key", http_client=client)


async def check(
    response: httpx2.Response,
) -> CheckWritten | BrokenOutput | ProviderUnavailable:
    return await assessor_answered_by(response).check(REQUEST, "Check.", SENTENCE)


def raw(text: str, stop_reason: str = "end_turn") -> RawAnswer:
    return RawAnswer(
        text=text,
        stop_reason=stop_reason,
        model_id="model-served",
        instructions_version=rubrics.VERSION,
    )


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    ("text", "stop_reason", "outcome"),
    [
        (ANSWER, "end_turn", CheckWritten),
        (SENTENCE, "end_turn", BrokenOutput),
        ('{"missing": [', "max_tokens", BrokenOutput),
        ("", "refusal", ProviderUnavailable),
    ],
    ids=["whole", "no JSON", "cut", "refused"],
)
async def test_each_answer_of_the_model_comes_with_its_raw_answer(
    text: str, stop_reason: str, outcome: type
) -> None:
    output = await check(message(text, stop_reason))

    assert type(output) is outcome
    assert output.raw == raw(text, stop_reason)


@pytest.mark.requirement("KEPT-003")
async def test_a_raw_answer_longer_than_its_bound_is_cut_and_the_answer_is_still_given() -> None:
    padded = ANSWER + " " * RAW_ANSWER_MAX_LENGTH

    output = await check(message(padded))

    assert isinstance(output, CheckWritten)
    assert output.raw == raw(padded[:RAW_ANSWER_MAX_LENGTH])


class AskedSchema(BaseModel):
    properties: dict[str, object]


class AskedFormat(BaseModel):
    format_schema: AskedSchema = Field(alias="schema")


class AskedOutput(BaseModel):
    format: AskedFormat


class Asked(BaseModel):
    """What of a request to the model says which format its answer takes."""

    output_config: AskedOutput


@pytest.mark.requirement("WORD-023")
@pytest.mark.parametrize(
    ("update", "extra"),
    [
        ({}, set[str]()),
        ({"words": ["crow"]}, {"words"}),
        ({"general_words": ["quondam"]}, {"words", "general_words"}),
        ({"words": ["crow"], "general_words": ["quondam"]}, {"words", "general_words"}),
    ],
    ids=["no words", "words", "general words", "both"],
)
async def test_the_format_asked_of_the_model_follows_from_the_words(
    update: dict[str, list[str]], extra: set[str]
) -> None:
    sent: list[bytes] = []

    def answered(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content)
        return message(ANSWER)

    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answered))
    assessor = AnthropicAssessor(api_key="test-key", http_client=client)

    _ = await assessor.check(REQUEST.model_copy(update=update), "Check.", SENTENCE)

    asked = Asked.model_validate_json(sent[0])
    plain = {"misunderstandings", "missing", "basic_questions", "inferential_questions"}
    assert set(asked.output_config.format.format_schema.properties) == plain | extra


REWORDED = json.dumps(
    {"items": [{"number": 1, "question": "Who sat there?", "options": ["a", "b", "c"]}]}
)
QUESTIONS = "<questions>\n1. Who sat?\n   - a\n   - b\n   - c\n</questions>"


class SentMessage(BaseModel):
    role: str
    content: str


class SentOutput(BaseModel):
    effort: str
    format: dict[str, object]


class SentRewording(BaseModel):
    """A request for a rewording, as the model gets it."""

    model: str
    max_tokens: int
    system: str
    messages: list[SentMessage]
    output_config: SentOutput


def rewording_assessor(
    response: httpx2.Response, sent: list[bytes], model: str | None = "model-rewording"
) -> AnthropicAssessor:
    def answered(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content)
        return response

    client = DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answered))
    return AnthropicAssessor(api_key="test-key", http_client=client, rewording_model=model)


@pytest.mark.requirement("QUIZ-010")
async def test_a_rewording_is_asked_of_its_model_with_the_questions_alone() -> None:
    sent: list[bytes] = []
    assessor = rewording_assessor(message(REWORDED), sent)

    output = await assessor.reword("Reword.", QUESTIONS)

    assert isinstance(output, QuestionsReworded)
    assert output.items == (
        RewordedQuestion(number=1, question="Who sat there?", options=("a", "b", "c")),
    )
    (request,) = sent
    asked = SentRewording.model_validate_json(request)
    assert (asked.model, asked.max_tokens) == ("model-rewording", rewording.MAX_TOKENS)
    assert asked.system == "Reword."
    assert asked.messages == [SentMessage(role="user", content=QUESTIONS)]
    assert asked.output_config.effort == rewording.EFFORT
    assert asked.output_config.format == {
        "type": "json_schema",
        "schema": transform_schema(rewording.Reworded),
    }


@pytest.mark.requirement("QUIZ-010")
async def test_without_a_model_no_rewording_is_asked() -> None:
    sent: list[bytes] = []
    assessor = rewording_assessor(message(REWORDED), sent, model=None)

    output = await assessor.reword("Reword.", QUESTIONS)

    assert output == ProviderUnavailable()
    assert sent == []
    assert AnthropicAssessor(api_key="test-key").rewording_model == rewording.MODEL


@pytest.mark.requirement("KEPT-003")
@pytest.mark.parametrize(
    ("text", "stop_reason", "outcome"),
    [
        (REWORDED, "end_turn", QuestionsReworded),
        (SENTENCE, "end_turn", BrokenOutput),
        ('{"items": [', "max_tokens", BrokenOutput),
        ("", "refusal", ProviderUnavailable),
    ],
    ids=["whole", "no JSON", "cut", "refused"],
)
async def test_each_answer_to_a_rewording_comes_with_its_raw_answer(
    text: str, stop_reason: str, outcome: type
) -> None:
    assessor = rewording_assessor(message(text, stop_reason), [])

    output = await assessor.reword("Reword.", QUESTIONS)

    assert type(output) is outcome
    assert output.raw == RawAnswer(
        text=text,
        stop_reason=stop_reason,
        model_id="model-served",
        instructions_version=rewording.VERSION,
    )


@pytest.mark.requirement("QUIZ-012")
async def test_a_rewording_that_the_service_fails_is_asked_once() -> None:
    sent: list[bytes] = []
    assessor = rewording_assessor(httpx2.Response(500, json={"type": "error"}), sent)

    output = await assessor.reword("Reword.", QUESTIONS)

    assert output == ProviderUnavailable()
    assert output.raw is None
    assert len(sent) == 1


@pytest.mark.requirement("KEPT-003")
async def test_an_outage_has_no_raw_answer() -> None:
    output = await check(httpx2.Response(400, json={"type": "error"}))

    assert output == ProviderUnavailable()
    assert output.raw is None


@pytest.mark.requirement("PRIV-005")
@pytest.mark.parametrize(
    "stop_reason", ["end_turn", "max_tokens", "refusal"], ids=["no JSON", "cut", "refused"]
)
async def test_no_log_line_holds_the_text_of_a_raw_answer(
    stop_reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("DEBUG"):
        _ = await assess(assessor_answered_by(message(SENTENCE, stop_reason)), REQUEST)

    assert caplog.records
    for record in caplog.records:
        assert SENTENCE not in JsonLines().format(record) + record.getMessage()
