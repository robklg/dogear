"""Whether an instance keeps photos and raw answers, and for how many days."""

import pytest

from dogear_api.composition import ConfigurationError, Wiring, production, retention_from
from dogear_application.kept import RetentionPeriod

VARIABLE = "DOGEAR_KEEP_PHOTOS"


@pytest.mark.requirement("KEPT-001")
@pytest.mark.parametrize(
    ("environment", "period"),
    [
        ({}, None),
        ({VARIABLE: ""}, None),
        ({VARIABLE: "on"}, RetentionPeriod(7)),
        ({VARIABLE: "1"}, RetentionPeriod(1)),
        ({VARIABLE: "14"}, RetentionPeriod(14)),
        ({VARIABLE: "30"}, RetentionPeriod(30)),
    ],
)
def test_the_retention_period_is_on_or_a_number_of_days(
    environment: dict[str, str], period: RetentionPeriod | None
) -> None:
    assert retention_from(environment) == period


@pytest.mark.requirement("KEPT-001")
@pytest.mark.parametrize(
    "value", ["0", "31", "-1", "7.5", "07", "yes", "off", "On", " 7", "/photos"]
)
def test_any_other_value_refuses_the_start(value: str) -> None:
    with pytest.raises(ConfigurationError, match=VARIABLE):
        _ = retention_from({VARIABLE: value})


@pytest.mark.requirement("KEPT-001")
def test_without_a_period_no_use_case_asks_for_raw_answers(wiring: Wiring) -> None:
    assert wiring.reading.raw_models is None
    assert wiring.assessment.raw_models is None
    assert wiring.kept.retention is None


@pytest.mark.requirement("KEPT-001")
@pytest.mark.parametrize(("value", "period"), [("", None), ("on", RetentionPeriod(7))])
async def test_the_instance_keeps_what_its_environment_says(
    monkeypatch: pytest.MonkeyPatch, value: str, period: RetentionPeriod | None
) -> None:
    monkeypatch.setenv(VARIABLE, value)
    monkeypatch.setenv("DOGEAR_DATABASE_URL", "postgresql+psycopg://nobody@localhost/none")
    monkeypatch.setenv("DOGEAR_WORKER_URL", "http://worker.test")
    monkeypatch.setenv("DOGEAR_BOOK_CATALOGUE", "none")
    monkeypatch.setenv("DOGEAR_FALLBACK_CATALOGUE", "none")

    instance = production()

    try:
        assert instance.wiring.kept.retention == period
        assert (instance.wiring.reading.raw_models is None) == (period is None)
        assert (instance.wiring.assessment.raw_models is None) == (period is None)
    finally:
        await instance.close()
