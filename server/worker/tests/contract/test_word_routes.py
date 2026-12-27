"""The hard words and the underlines of the worker at its boundary: the contract over HTTP."""

import base64

import httpx
import pytest

from dogear_worker.app import (
    HARD_WORD_MODEL_VARIABLE,
    PAGE_READER_VARIABLE,
    UNDERLINE_MODEL_VARIABLE,
    ConfigurationError,
    add_word_finders,
    build_app,
    hard_word_finder_from,
    underline_finder_from,
)
from dogear_worker.ports import HardWordFinder, UnderlineFinder
from dogear_worker.providers.anthropic_hard_word_finder import AnthropicHardWordFinder
from dogear_worker.providers.anthropic_underline_finder import AnthropicUnderlineFinder
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_hard_word_finder import FixedHardWordFinder
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.fixed_underline_finder import FixedUnderlineFinder
from dogear_worker.providers.no_hard_word_finder import NoHardWordFinder
from dogear_worker.providers.no_underline_finder import NoUnderlineFinder
from dogear_worker_contract.hard_words import (
    HARD_WORDS_PATH,
    HardWordsRequest,
    HardWordsResponse,
)
from dogear_worker_contract.underlines import (
    UNDERLINES_PATH,
    UnderlinesRequest,
    UnderlinesResponse,
)

HARD = HardWordsRequest(
    language="en", passage=["An owl counted the stars."], youngest=9, oldest=None
).model_dump_json()
PHOTO = UnderlinesRequest(
    photo=base64.b64encode(b"a photo").decode(), media_type="image/jpeg"
).model_dump_json()


async def post(
    path: str,
    body: str,
    hard: HardWordFinder | None = None,
    underlines: UnderlineFinder | None = None,
) -> httpx.Response:
    app = add_word_finders(
        build_app(FixedProvider(), FixedRecogniser()),
        hard or FixedHardWordFinder(),
        underlines or FixedUnderlineFinder(),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://worker.test") as client:
        return await client.post(path, content=body, headers={"content-type": "application/json"})


@pytest.mark.requirement("WORD-010")
async def test_the_fixed_finders_answer_both_routes() -> None:
    hard = await post(HARD_WORDS_PATH, HARD)
    underlined = await post(UNDERLINES_PATH, PHOTO)

    assert (hard.status_code, underlined.status_code) == (200, 200)
    found = HardWordsResponse.model_validate_json(hard.content)
    marked = UnderlinesResponse.model_validate_json(underlined.content)
    assert (found.words, found.model_id) == (["counted"], "fixed")
    assert (marked.words, marked.model_id) == (["stars"], "fixed")


@pytest.mark.requirement("ASM-011", "WORD-010")
async def test_no_finder_is_unavailable() -> None:
    hard = await post(HARD_WORDS_PATH, HARD, hard=NoHardWordFinder())
    underlined = await post(UNDERLINES_PATH, PHOTO, underlines=NoUnderlineFinder())

    assert (hard.status_code, hard.json()) == (503, {"code": "hard_word_finder_unavailable"})
    assert (underlined.status_code, underlined.json()) == (
        503,
        {"code": "underline_finder_unavailable"},
    )


@pytest.mark.requirement("PRIV-002", "ASM-011")
@pytest.mark.parametrize(
    ("path", "body"),
    [
        (HARD_WORDS_PATH, HARD[:-1] + ',"reader":"someone"}'),
        (UNDERLINES_PATH, PHOTO[:-1] + ',"reader":"someone"}'),
        (UNDERLINES_PATH, '{"photo":"not base64","media_type":"image/jpeg"}'),
    ],
)
async def test_a_request_outside_the_contract_is_refused(path: str, body: str) -> None:
    response = await post(path, body)

    assert (response.status_code, response.json()) == (422, {"code": "request_malformed"})


@pytest.mark.parametrize(
    ("name", "hard", "underlines"),
    [
        ("fixed", FixedHardWordFinder, FixedUnderlineFinder),
        ("none", NoHardWordFinder, NoUnderlineFinder),
        ("anthropic", AnthropicHardWordFinder, AnthropicUnderlineFinder),
    ],
)
def test_the_page_reader_setting_chooses_the_finders(
    name: str, hard: type, underlines: type
) -> None:
    environment = {PAGE_READER_VARIABLE: name, "ANTHROPIC_API_KEY": "key"}

    assert type(hard_word_finder_from(environment)) is hard
    assert type(underline_finder_from(environment)) is underlines


def test_other_models_can_find_words() -> None:
    environment = {
        PAGE_READER_VARIABLE: "anthropic",
        "ANTHROPIC_API_KEY": "key",
        HARD_WORD_MODEL_VARIABLE: "a-model",
        UNDERLINE_MODEL_VARIABLE: "another-model",
    }

    hard = hard_word_finder_from(environment)
    underlines = underline_finder_from(environment)

    assert isinstance(hard, AnthropicHardWordFinder)
    assert isinstance(underlines, AnthropicUnderlineFinder)
    assert (hard.model, underlines.model) == ("a-model", "another-model")


@pytest.mark.parametrize("environment", [{}, {PAGE_READER_VARIABLE: "anthropic"}])
def test_an_unknown_name_or_a_missing_key_refuses_to_start(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        _ = hard_word_finder_from(environment)
    with pytest.raises(ConfigurationError):
        _ = underline_finder_from(environment)
