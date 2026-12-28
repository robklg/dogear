import pytest
from fastapi import FastAPI

from dogear_worker.app import (
    ANTHROPIC_KEY_VARIABLE,
    LLM_PROVIDER_VARIABLE,
    PAGE_MODEL_VARIABLE,
    PAGE_READER_VARIABLE,
    PHOTO_MODEL_VARIABLE,
    RECOGNISER_VARIABLE,
    TEXT_MODEL_VARIABLE,
    ConfigurationError,
    create_app,
    page_reader_from,
    provider_from,
    recogniser_from,
)
from dogear_worker.providers.anthropic_page_reader import (
    DEFAULT_PAGE_MODEL,
    AnthropicPageReader,
)
from dogear_worker.providers.anthropic_recogniser import (
    DEFAULT_PHOTO_MODEL,
    DEFAULT_TEXT_MODEL,
    AnthropicRecogniser,
)
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_page_reader import FixedPageReader
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.no_recogniser import NoRecogniser


@pytest.mark.requirement("ASM-007")
@pytest.mark.parametrize(
    "environment",
    [{}, {LLM_PROVIDER_VARIABLE: ""}, {LLM_PROVIDER_VARIABLE: "unheard-of"}],
)
def test_a_worker_without_a_known_llm_provider_does_not_start(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError):
        _ = provider_from(environment)


def test_the_fixed_provider_is_chosen_by_its_name() -> None:
    assert provider_from({LLM_PROVIDER_VARIABLE: "fixed"}) == FixedProvider()


@pytest.mark.requirement("ASM-007")
def test_the_worker_process_reads_the_llm_provider_from_its_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(LLM_PROVIDER_VARIABLE, raising=False)
    with pytest.raises(ConfigurationError):
        _ = create_app()

    monkeypatch.setenv(LLM_PROVIDER_VARIABLE, "fixed")
    monkeypatch.setenv(RECOGNISER_VARIABLE, "fixed")
    monkeypatch.setenv(PAGE_READER_VARIABLE, "fixed")
    assert isinstance(create_app(), FastAPI)


@pytest.mark.requirement("ASM-012")
def test_the_worker_process_reads_the_recogniser_from_its_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(LLM_PROVIDER_VARIABLE, "fixed")
    monkeypatch.delenv(RECOGNISER_VARIABLE, raising=False)
    with pytest.raises(ConfigurationError):
        _ = create_app()


@pytest.mark.requirement("ASM-012")
@pytest.mark.parametrize(
    "environment",
    [
        {},
        {RECOGNISER_VARIABLE: ""},
        {RECOGNISER_VARIABLE: "unheard-of"},
        {RECOGNISER_VARIABLE: "anthropic"},
        {RECOGNISER_VARIABLE: "anthropic", ANTHROPIC_KEY_VARIABLE: ""},
    ],
)
def test_a_worker_without_a_known_recogniser_does_not_start(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError):
        _ = recogniser_from(environment)


@pytest.mark.requirement("ASM-012")
def test_the_recogniser_is_chosen_by_its_name() -> None:
    assert recogniser_from({RECOGNISER_VARIABLE: "fixed"}) == FixedRecogniser()
    assert isinstance(recogniser_from({RECOGNISER_VARIABLE: "none"}), NoRecogniser)
    assert isinstance(
        recogniser_from({RECOGNISER_VARIABLE: "anthropic", ANTHROPIC_KEY_VARIABLE: "key"}),
        AnthropicRecogniser,
    )


def test_the_anthropic_page_reader_is_chosen_with_its_key_and_model() -> None:
    environment = {PAGE_READER_VARIABLE: "anthropic", ANTHROPIC_KEY_VARIABLE: "key"}

    reader = page_reader_from(environment)
    configured = page_reader_from({**environment, PAGE_MODEL_VARIABLE: "model-a"})

    assert isinstance(reader, AnthropicPageReader)
    assert reader.model == DEFAULT_PAGE_MODEL
    assert isinstance(configured, AnthropicPageReader)
    assert configured.model == "model-a"


@pytest.mark.parametrize("value", ["on", "7", "/a/folder"])
def test_the_value_that_keeps_photos_does_not_change_the_page_reader(value: str) -> None:
    environment = {PAGE_READER_VARIABLE: "fixed", "DOGEAR_KEEP_PHOTOS": value}

    assert isinstance(page_reader_from(environment), FixedPageReader)


@pytest.mark.requirement("SCAN-007")
@pytest.mark.parametrize(
    "environment",
    [
        {PAGE_READER_VARIABLE: "anthropic"},
        {PAGE_READER_VARIABLE: "anthropic", ANTHROPIC_KEY_VARIABLE: ""},
    ],
    ids=["no key", "empty key"],
)
def test_the_anthropic_page_reader_does_not_start_without_a_key(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError):
        _ = page_reader_from(environment)


def test_the_anthropic_recogniser_takes_its_models_from_the_environment() -> None:
    environment = {
        RECOGNISER_VARIABLE: "anthropic",
        ANTHROPIC_KEY_VARIABLE: "key",
        PHOTO_MODEL_VARIABLE: "model-a",
        TEXT_MODEL_VARIABLE: "model-b",
    }

    recogniser = recogniser_from(environment)

    assert isinstance(recogniser, AnthropicRecogniser)
    assert recogniser.photo_model == "model-a"
    assert recogniser.text_model == "model-b"
    default = AnthropicRecogniser(api_key="key")
    assert default.photo_model == DEFAULT_PHOTO_MODEL
    assert default.text_model == DEFAULT_TEXT_MODEL
