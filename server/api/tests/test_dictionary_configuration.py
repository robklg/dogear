"""Which dictionary an instance asks about unknown words, if any."""

import pytest

from dogear_adapters.fixed_dictionary import FixedDictionary
from dogear_adapters.wiktionary import WiktionaryDictionary
from dogear_api.composition import (
    DICTIONARY_CONTACT_VARIABLE,
    DICTIONARY_VARIABLE,
    ConfigurationError,
    Wiring,
    dictionary_from,
    production,
)


@pytest.mark.requirement("WORD-021")
@pytest.mark.parametrize(
    "environment",
    [{}, {DICTIONARY_VARIABLE: ""}, {DICTIONARY_VARIABLE: "none"}],
    ids=["no value", "empty", "none"],
)
def test_without_a_dictionary_in_its_configuration_an_instance_has_none(
    environment: dict[str, str],
) -> None:
    assert dictionary_from(environment) == (None, None)


@pytest.mark.requirement("WORD-021")
async def test_the_configuration_names_the_dictionary() -> None:
    fixed, no_client = dictionary_from({DICTIONARY_VARIABLE: "fixed"})
    wiktionary, client = dictionary_from(
        {DICTIONARY_VARIABLE: "wiktionary", DICTIONARY_CONTACT_VARIABLE: "a" * 200}
    )

    assert isinstance(fixed, FixedDictionary)
    assert no_client is None
    assert isinstance(wiktionary, WiktionaryDictionary)
    assert client is not None
    assert client.headers["user-agent"] == f"dogear/1 ({'a' * 200})"
    await client.aclose()


@pytest.mark.requirement("WORD-021")
@pytest.mark.parametrize(
    ("variable", "value"),
    [
        (DICTIONARY_VARIABLE, "Wiktionary"),
        (DICTIONARY_CONTACT_VARIABLE, "a\r\nb"),
        (DICTIONARY_CONTACT_VARIABLE, "a\n"),
        (DICTIONARY_CONTACT_VARIABLE, "a (b)"),
        (DICTIONARY_CONTACT_VARIABLE, "café"),
        (DICTIONARY_CONTACT_VARIABLE, "a" * 201),
    ],
)
def test_any_other_value_refuses_the_start(variable: str, value: str) -> None:
    with pytest.raises(ConfigurationError, match=variable):
        _ = dictionary_from({DICTIONARY_VARIABLE: "wiktionary", variable: value})


@pytest.mark.requirement("WORD-021")
async def test_the_instance_has_the_dictionary_of_its_environment_and_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(DICTIONARY_VARIABLE, "wiktionary")
    monkeypatch.setenv("DOGEAR_DATABASE_URL", "postgresql+psycopg://nobody@localhost/none")
    monkeypatch.setenv("DOGEAR_WORKER_URL", "http://worker.test")
    monkeypatch.setenv("DOGEAR_BOOK_CATALOGUE", "none")
    monkeypatch.setenv("DOGEAR_FALLBACK_CATALOGUE", "none")

    instance = production()
    dictionary = instance.wiring.assessment.dictionary
    try:
        assert isinstance(dictionary, WiktionaryDictionary)
        assert instance.wiring.kept.dictionary is dictionary
    finally:
        await instance.close()

    assert dictionary.client.is_closed


@pytest.mark.requirement("WORD-021")
def test_a_wiring_without_a_dictionary_gives_the_use_cases_none(wiring: Wiring) -> None:
    assert wiring.assessment.dictionary is None
    assert wiring.kept.dictionary is None
