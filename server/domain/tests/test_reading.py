from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

import pytest

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    Pause,
    Reading,
    StatedReadingTime,
    Summary,
    SummaryText,
    add_summary,
    complete_with_summary,
    complete_without_summary,
    dated,
    day_of,
    may_discard,
    start_reading,
    state_reading_time,
    stop_reading,
)
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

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
    completed = complete_with_summary(AWAITING_SUMMARY, SUMMARY, "a" * 4000, at=WRITTEN)

    assert isinstance(completed, Completed)


@pytest.mark.requirement("SUM-001")
def test_a_summary_longer_than_the_maximum_is_refused() -> None:
    completed = complete_with_summary(AWAITING_SUMMARY, SUMMARY, "a" * 4001, at=WRITTEN)

    assert completed == Rejected("summary_too_long")


HANDED_IN = CompletedWithoutSummary(
    id=SESSION,
    reader=READER,
    book=BOOK,
    started_at=START,
    stopped_at=STOP,
    completed_at=WRITTEN,
)


@pytest.mark.requirement("SES-008")
@pytest.mark.parametrize("at", [STOP, WRITTEN])
def test_a_stopped_session_is_completed_without_a_summary(at: datetime) -> None:
    completed = complete_without_summary(AWAITING_SUMMARY, at=at)

    assert completed == replace(HANDED_IN, completed_at=at)


@pytest.mark.requirement("SES-008")
@pytest.mark.parametrize("session", [READING, COMPLETED], ids=["reading", "with a summary"])
def test_only_a_stopped_session_is_completed_without_a_summary(
    session: Reading | Completed,
) -> None:
    completed = complete_without_summary(session, at=WRITTEN)

    assert completed == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-002")
def test_a_hand_in_before_the_stop_is_refused() -> None:
    completed = complete_without_summary(AWAITING_SUMMARY, at=STOP - timedelta(seconds=1))

    assert completed == Rejected("reading_session_completed_before_stop")


@pytest.mark.requirement("SES-003")
def test_a_repeated_hand_in_at_the_same_moment_returns_the_recorded_state() -> None:
    assert complete_without_summary(HANDED_IN, at=WRITTEN) == HANDED_IN


@pytest.mark.requirement("SES-003")
def test_a_repeated_hand_in_at_another_moment_is_refused() -> None:
    completed = complete_without_summary(HANDED_IN, at=WRITTEN + timedelta(seconds=1))

    assert completed == Rejected("reading_session_not_awaiting_summary")


LATER = WRITTEN + timedelta(minutes=1)


@pytest.mark.requirement("SES-010")
@pytest.mark.parametrize("session", [COMPLETED, HANDED_IN], ids=["with a summary", "without one"])
@pytest.mark.parametrize("minutes", [1, 20])
def test_a_reader_states_how_long_they_read(
    session: Completed | CompletedWithoutSummary, minutes: int
) -> None:
    stated = state_reading_time(session, minutes, at=LATER)

    assert stated == StatedReadingTime(SESSION, minutes, LATER)


@pytest.mark.requirement("SES-010")
def test_a_reading_time_longer_than_the_timer_is_refused() -> None:
    assert state_reading_time(HANDED_IN, 21, at=LATER) == Rejected("reading_time_too_long")


@pytest.mark.requirement("SES-010")
def test_only_full_minutes_of_the_timer_can_be_stated() -> None:
    session = replace(HANDED_IN, stopped_at=STOP - timedelta(seconds=1))

    assert state_reading_time(session, 20, at=LATER) == Rejected("reading_time_too_long")


@pytest.mark.requirement("SES-010")
def test_a_timer_under_a_minute_takes_no_stated_time() -> None:
    session = replace(HANDED_IN, stopped_at=START + timedelta(seconds=59))

    assert state_reading_time(session, 1, at=LATER) == Rejected("reading_time_too_long")


@pytest.mark.requirement("SES-010")
def test_the_timer_is_counted_across_time_zones() -> None:
    zone = timezone(timedelta(hours=2))
    session = replace(HANDED_IN, started_at=START.astimezone(zone))

    assert isinstance(state_reading_time(session, 20, at=LATER), StatedReadingTime)
    assert state_reading_time(session, 21, at=LATER) == Rejected("reading_time_too_long")


@pytest.mark.requirement("SES-010")
@pytest.mark.parametrize("minutes", [0, -1])
def test_a_reading_time_below_a_minute_is_a_fault(minutes: int) -> None:
    with pytest.raises(ValueError, match="at least a minute"):
        _ = state_reading_time(HANDED_IN, minutes, at=LATER)


@pytest.mark.requirement("SES-010")
@pytest.mark.parametrize("session", [READING, AWAITING_SUMMARY], ids=["reading", "stopped"])
def test_only_a_handed_in_session_takes_a_stated_time(
    session: Reading | AwaitingSummary,
) -> None:
    stated = state_reading_time(session, 10, at=LATER)

    assert stated == Rejected("reading_session_not_completed")


@pytest.mark.requirement("SES-001")
def test_a_handed_in_session_takes_no_summary_and_no_stop() -> None:
    summarised = complete_with_summary(HANDED_IN, SUMMARY, TEXT, at=WRITTEN)
    stopped = stop_reading(HANDED_IN, at=STOP)

    assert summarised == Rejected("reading_session_not_awaiting_summary")
    assert stopped == Rejected("reading_session_not_reading")
    assert may_discard(HANDED_IN) == Rejected("reading_session_completed")


@pytest.mark.requirement("SES-022")
@pytest.mark.parametrize("at", [STOP, WRITTEN], ids=["at the stop", "later"])
def test_a_summary_takes_the_place_of_a_hand_in_without_one(at: datetime) -> None:
    handed_in = replace(
        HANDED_IN,
        goals=("comprehension",),
        day=START.date(),
        pauses=(Pause(START + timedelta(minutes=5), START + timedelta(minutes=8), START.date()),),
    )

    added = add_summary(handed_in, SUMMARY, f"  {TEXT}\n", at, answered=False)

    assert added == Completed(
        id=SESSION,
        reader=READER,
        book=BOOK,
        started_at=START,
        stopped_at=STOP,
        summary=Summary(id=SUMMARY, text=SummaryText(TEXT), written_at=at),
        goals=handed_in.goals,
        day=handed_in.day,
        pauses=handed_in.pauses,
    )
    assert isinstance(added, Completed)
    assert state_reading_time(added, 10, at=LATER) == state_reading_time(handed_in, 10, at=LATER)


@pytest.mark.requirement("SES-022")
def test_a_summary_after_an_answer_is_refused() -> None:
    added = add_summary(HANDED_IN, SUMMARY, TEXT, WRITTEN, answered=True)

    assert added == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-022")
@pytest.mark.parametrize(
    ("text", "at", "code"),
    [
        (" \n ", WRITTEN, "summary_blank"),
        ("a" * 4001, WRITTEN, "summary_too_long"),
        (TEXT, STOP - timedelta(seconds=1), "summary_written_before_stop"),
    ],
    ids=["blank", "too long", "before the stop"],
)
def test_a_summary_after_a_hand_in_is_checked_as_any_summary(
    text: str, at: datetime, code: str
) -> None:
    assert add_summary(HANDED_IN, SUMMARY, text, at, answered=False) == Rejected(code)


@pytest.mark.requirement("SES-022")
def test_the_longest_summary_is_added() -> None:
    added = add_summary(HANDED_IN, SUMMARY, "a" * 4000, WRITTEN, answered=False)

    assert isinstance(added, Completed)


@pytest.mark.requirement("SES-014")
def test_each_state_of_a_reading_session_holds_the_goals_of_its_start() -> None:
    goals: tuple[Skill, ...] = ("vocabulary", "reading_speed")
    session = start_reading(SESSION, READER, BOOK, at=START, goals=goals)
    stopped = stop_reading(session, at=STOP)
    assert isinstance(stopped, AwaitingSummary)
    summarised = complete_with_summary(stopped, SUMMARY, TEXT, at=WRITTEN)
    handed_in = complete_without_summary(stopped, at=WRITTEN)
    assert isinstance(summarised, Completed)
    assert isinstance(handed_in, CompletedWithoutSummary)

    assert [session.goals, stopped.goals, summarised.goals, handed_in.goals] == [goals] * 4


@pytest.mark.requirement("SES-014")
def test_a_reading_session_keeps_each_goal_of_its_start_once() -> None:
    session = start_reading(
        SESSION, READER, BOOK, at=START, goals=["reading_speed", "vocabulary", "reading_speed"]
    )

    assert session.goals == ("vocabulary", "reading_speed")


@pytest.mark.requirement("SES-014")
def test_a_reading_session_that_starts_without_goals_has_none() -> None:
    assert start_reading(SESSION, READER, BOOK, at=START).goals == ()


@pytest.mark.requirement("SES-015")
@pytest.mark.parametrize(
    ("hours", "minute", "expected"),
    [
        (1, "23:30", date(2026, 3, 14)),
        (1, "00:30", date(2026, 3, 15)),
        (-5, "23:30", date(2026, 3, 14)),
        (-5, "00:30", date(2026, 3, 15)),
        (0, "23:30", date(2026, 3, 14)),
        (0, "00:30", date(2026, 3, 15)),
    ],
)
def test_the_day_is_the_date_where_the_reader_is(hours: int, minute: str, expected: date) -> None:
    offset = timezone(timedelta(hours=hours))
    hour, minutes = (int(part) for part in minute.split(":"))
    moment = datetime(expected.year, expected.month, expected.day, hour, minutes, tzinfo=offset)

    assert day_of(moment) == expected


@pytest.mark.requirement("SES-015")
def test_each_state_of_a_reading_session_holds_the_day_of_its_start() -> None:
    day = date(2026, 3, 15)
    offset = timezone(timedelta(hours=10))
    session = dated(start_reading(SESSION, READER, BOOK, at=START.astimezone(offset)))
    stopped = stop_reading(session, at=STOP)
    assert isinstance(stopped, AwaitingSummary)
    summarised = complete_with_summary(stopped, SUMMARY, TEXT, at=WRITTEN)
    handed_in = complete_without_summary(stopped, at=WRITTEN)
    assert isinstance(summarised, Completed)
    assert isinstance(handed_in, CompletedWithoutSummary)

    assert [session.day, stopped.day, summarised.day, handed_in.day] == [day] * 4
