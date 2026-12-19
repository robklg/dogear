from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    SUMMARY_MAX_LENGTH,
    AwaitingSummary,
    Completed,
    Reading,
    Summary,
    SummaryText,
    complete_with_summary,
    start_reading,
    stop_reading,
)
from dogear_domain.rejection import Rejected

SESSION = ReadingSessionId(UUID(int=1))
READER = AccountId(UUID(int=2))
BOOK = BookId(UUID(int=3))
SUMMARY = SummaryId(UUID(int=4))
OTHER_SUMMARY = SummaryId(UUID(int=5))
OTHER_TEXT = "A crow drops a cheese."
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STOP = START + timedelta(minutes=20)
WRITTEN = STOP + timedelta(minutes=5)
TEXT = "A fox outwits a crow."

READING = Reading(id=SESSION, reader=READER, book=BOOK, started_at=START)
AWAITING_SUMMARY = AwaitingSummary(
    id=SESSION, reader=READER, book=BOOK, started_at=START, stopped_at=STOP
)
COMPLETED = Completed(
    id=SESSION,
    reader=READER,
    book=BOOK,
    started_at=START,
    stopped_at=STOP,
    summary=Summary(id=SUMMARY, text=SummaryText(TEXT), written_at=WRITTEN),
)


@pytest.mark.requirement("SES-001")
def test_a_reading_session_starts_in_the_state_reading() -> None:
    session = start_reading(SESSION, READER, BOOK, at=START)

    assert session == READING


@pytest.mark.requirement("SES-001")
def test_a_reader_who_stops_reading_awaits_a_summary() -> None:
    stopped = stop_reading(READING, at=STOP)

    assert stopped == AWAITING_SUMMARY


@pytest.mark.requirement("SES-001")
def test_a_summary_completes_a_reading_session_that_awaits_it() -> None:
    completed = complete_with_summary(AWAITING_SUMMARY, SUMMARY, TEXT, at=WRITTEN)

    assert completed == COMPLETED


@pytest.mark.requirement("SES-001")
@pytest.mark.parametrize("session", [AWAITING_SUMMARY, COMPLETED])
def test_only_a_session_in_the_state_reading_can_stop(session: AwaitingSummary | Completed) -> None:
    stopped = stop_reading(session, at=WRITTEN)

    assert stopped == Rejected("reading_session_not_reading")


@pytest.mark.requirement("SES-001")
def test_a_session_in_the_state_reading_accepts_no_summary() -> None:
    completed = complete_with_summary(READING, SUMMARY, TEXT, at=WRITTEN)

    assert completed == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-001")
def test_a_completed_session_accepts_no_other_summary() -> None:
    completed = complete_with_summary(COMPLETED, OTHER_SUMMARY, OTHER_TEXT, at=WRITTEN)

    assert completed == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-002")
def test_a_reading_session_can_stop_at_the_moment_it_started() -> None:
    stopped = stop_reading(READING, at=START)

    assert stopped == AwaitingSummary(
        id=SESSION, reader=READER, book=BOOK, started_at=START, stopped_at=START
    )


@pytest.mark.requirement("SES-002")
def test_a_stop_before_the_start_is_refused() -> None:
    stopped = stop_reading(READING, at=START - timedelta(seconds=1))

    assert stopped == Rejected("reading_session_stopped_before_start")


@pytest.mark.requirement("SES-002")
def test_a_summary_written_before_the_stop_is_refused() -> None:
    completed = complete_with_summary(
        AWAITING_SUMMARY, SUMMARY, TEXT, at=STOP - timedelta(seconds=1)
    )

    assert completed == Rejected("summary_written_before_stop")


@pytest.mark.requirement("SES-003")
def test_a_repeated_stop_at_the_same_moment_returns_the_recorded_state() -> None:
    stopped = stop_reading(AWAITING_SUMMARY, at=STOP)

    assert stopped == AWAITING_SUMMARY


@pytest.mark.requirement("SES-003")
def test_a_repeated_summary_with_the_same_content_returns_the_recorded_state() -> None:
    completed = complete_with_summary(COMPLETED, OTHER_SUMMARY, f" {TEXT} ", at=WRITTEN)

    assert completed == COMPLETED


@pytest.mark.requirement("SES-003")
def test_a_repeated_summary_at_another_moment_is_refused() -> None:
    completed = complete_with_summary(
        COMPLETED, OTHER_SUMMARY, TEXT, at=WRITTEN + timedelta(seconds=1)
    )

    assert completed == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("SUM-001")
def test_a_summary_keeps_its_text_without_the_surrounding_whitespace() -> None:
    completed = complete_with_summary(AWAITING_SUMMARY, SUMMARY, f"  {TEXT}\n", at=WRITTEN)

    assert completed == COMPLETED


@pytest.mark.requirement("SUM-001")
@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_a_blank_summary_is_refused(text: str) -> None:
    completed = complete_with_summary(AWAITING_SUMMARY, SUMMARY, text, at=WRITTEN)

    assert completed == Rejected("summary_blank")


@pytest.mark.requirement("SUM-001")
def test_a_summary_of_the_maximum_length_is_accepted() -> None:
    completed = complete_with_summary(
        AWAITING_SUMMARY, SUMMARY, "a" * SUMMARY_MAX_LENGTH, at=WRITTEN
    )

    assert isinstance(completed, Completed)


@pytest.mark.requirement("SUM-001")
def test_a_summary_longer_than_the_maximum_is_refused() -> None:
    completed = complete_with_summary(
        AWAITING_SUMMARY, SUMMARY, "a" * (SUMMARY_MAX_LENGTH + 1), at=WRITTEN
    )

    assert completed == Rejected("summary_too_long")
