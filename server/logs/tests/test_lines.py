import json
import logging
from uuid import UUID

import pytest

from dogear_logs.events import get_logger
from dogear_logs.lines import REQUEST_ID, JsonLines, line_of

LOGGER = "dogear_logs.tests"
SUMMARY = UUID(int=301)
REQUEST = UUID(int=302)
# Stands for what a person wrote: a title, a name, the text of a summary.
ENTERED = "A fox outwits a crow."

logger = get_logger(LOGGER)


class StorageError(Exception):
    """Stands for the error of a library, whose message quotes the data it failed on."""


def look_up_entered_text() -> None:
    raise KeyError(ENTERED)


def fail_on_entered_text() -> None:
    try:
        look_up_entered_text()
    except KeyError as error:
        raise StorageError(f"could not store {ENTERED}") from error


def test_a_line_holds_its_event_its_level_its_logger_and_its_fields(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        logger.info("assessment_recorded", summary=SUMMARY, attempts=2, code="assessor_unavailable")

    (record,) = caplog.records
    line = line_of(record)
    assert line["event"] == "assessment_recorded"
    assert line["level"] == "info"
    assert line["logger"] == LOGGER
    assert line["summary"] == SUMMARY
    assert line["attempts"] == 2
    assert line["code"] == "assessor_unavailable"


def test_a_line_is_one_json_object_with_the_time_in_utc(caplog: pytest.LogCaptureFixture) -> None:
    logger.warning("assessment_postponed", summary=SUMMARY)

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert "\n" not in text
    assert json.loads(text)["summary"] == str(SUMMARY)
    assert json.loads(text)["level"] == "warning"
    assert str(line_of(record)["time"]).endswith("+00:00")


@pytest.mark.requirement("PRIV-003")
def test_a_fault_leaves_the_classes_and_the_places_without_the_messages(
    caplog: pytest.LogCaptureFixture,
) -> None:
    try:
        fail_on_entered_text()
    except StorageError:
        logger.exception("work_failed", summary=SUMMARY)

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert ENTERED not in text
    assert line_of(record)["level"] == "error"
    assert line_of(record)["event"] == "work_failed"
    assert json.loads(text)["fault"][0]["class"] == f"{StorageError.__module__}.StorageError"
    assert json.loads(text)["fault"][1]["class"] == "KeyError"
    assert "fail_on_entered_text" in text
    assert "look_up_entered_text" in text


@pytest.mark.requirement("PRIV-003")
def test_an_exception_as_a_field_leaves_its_classes_without_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = StorageError(f"could not store {ENTERED}")
    error.__cause__ = KeyError(ENTERED)

    logger.warning("answer_unusable", cause=error)

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert ENTERED not in text
    assert json.loads(text)["cause"] == [f"{StorageError.__module__}.StorageError", "KeyError"]


@pytest.mark.requirement("PRIV-003")
def test_a_line_of_a_library_leaves_out_the_values_of_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logging.getLogger("library").warning("could not serve %s", ENTERED)

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert ENTERED not in text
    assert json.loads(text)["message"] == "could not serve %s"


@pytest.mark.requirement("PRIV-003")
def test_a_fault_that_a_library_logs_leaves_out_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    try:
        fail_on_entered_text()
    except StorageError:
        logging.getLogger("library").exception("Exception in ASGI application")

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert ENTERED not in text
    assert json.loads(text)["fault"][0]["class"] == f"{StorageError.__module__}.StorageError"
    assert json.loads(text)["fault"][1]["class"] == "KeyError"


def test_a_line_within_a_request_holds_the_id_of_the_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = REQUEST_ID.set(REQUEST)
    logger.warning("assessment_postponed")
    REQUEST_ID.reset(token)
    logger.warning("assessment_postponed")

    within, outside = (line_of(record) for record in caplog.records)
    assert within["request_id"] == REQUEST
    assert "request_id" not in outside


def test_a_field_does_not_replace_a_fixed_part_of_the_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger.warning("assessment_postponed", level=3)

    (record,) = caplog.records
    assert line_of(record)["level"] == "warning"


def test_a_line_at_level_error_needs_no_exception_that_is_handled(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger.error("assessment_postponed", summary=SUMMARY, cause=StorageError(ENTERED))

    (record,) = caplog.records
    text = JsonLines().format(record)
    assert line_of(record)["level"] == "error"
    assert "fault" not in line_of(record)
    assert ENTERED not in text
