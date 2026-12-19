import pytest
from fastapi import FastAPI

from dogear_worker.app import LLM_PROVIDER_VARIABLE, ConfigurationError, create_app, provider_from
from dogear_worker.providers.fixed import FixedProvider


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
    assert isinstance(create_app(), FastAPI)
