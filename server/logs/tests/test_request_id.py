from uuid import UUID

import pytest

from dogear_logs import request_id
from dogear_logs.events import get_logger
from dogear_logs.lines import line_of

logger = get_logger("dogear_logs.tests")


def test_work_outside_a_request_gets_an_id_that_its_lines_hold(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with request_id.fresh() as work:
        logger.warning("assessment_postponed")
    logger.warning("assessment_postponed")

    within, outside = (line_of(record) for record in caplog.records)
    assert within["request_id"] == work
    assert "request_id" not in outside


def test_each_piece_of_work_gets_an_id_of_its_own() -> None:
    with request_id.fresh() as first:
        pass
    with request_id.fresh() as second:
        pass

    assert first != second


@pytest.mark.requirement("LOG-002")
def test_the_header_for_another_component_holds_the_id_of_the_work() -> None:
    with request_id.fresh() as work:
        header = request_id.header()

    assert header == {"x-request-id": str(work)}
    assert request_id.header() == {}


@pytest.mark.parametrize(
    "value",
    [b"", b"a-fox-outwits-a-crow", b"00000000-0000-0000-0000-00000000012", b"\xff\xfe"],
)
def test_a_value_that_is_no_id_is_not_read(value: bytes) -> None:
    assert request_id.read(value) is None


def test_an_id_is_read_from_its_usual_form() -> None:
    assert request_id.read(b"00000000-0000-0000-0000-00000000012e") == UUID(int=302)
