"""Reading sessions and the summaries that complete them.

A reading session has three states, each its own type: ``Reading``, then
``AwaitingSummary``, then ``Completed``. A transition returns the next state
and leaves its input unchanged.

The device of the reader records each moment and sends it, repeatedly when
an answer is lost. A transition therefore takes the moment as ``at``, refuses
a moment that is out of order, and returns the recorded state for a repeat.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NewType, assert_never

from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.rejection import Rejected

SUMMARY_MAX_LENGTH = 4000

SummaryText = NewType("SummaryText", str)
type StopRejection = Literal["reading_session_not_reading", "reading_session_stopped_before_start"]
type SummaryTextRejection = Literal["summary_blank", "summary_too_long"]
type SummaryRejection = (
    Literal["reading_session_not_awaiting_summary", "summary_written_before_stop"]
    | SummaryTextRejection
)


@dataclass(frozen=True, slots=True)
class Summary:
    id: SummaryId
    text: SummaryText
    written_at: datetime


@dataclass(frozen=True, slots=True)
class Reading:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime


@dataclass(frozen=True, slots=True)
class AwaitingSummary:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    stopped_at: datetime


@dataclass(frozen=True, slots=True)
class Completed:
    id: ReadingSessionId
    reader: AccountId
    book: BookId
    started_at: datetime
    stopped_at: datetime
    summary: Summary


type ReadingSession = Reading | AwaitingSummary | Completed


def parse_summary_text(text: str) -> SummaryText | Rejected[SummaryTextRejection]:
    stripped = text.strip()
    if not stripped:
        return Rejected("summary_blank")
    if len(stripped) > SUMMARY_MAX_LENGTH:
        return Rejected("summary_too_long")
    return SummaryText(stripped)


def start_reading(
    session_id: ReadingSessionId, reader: AccountId, book: BookId, at: datetime
) -> Reading:
    return Reading(id=session_id, reader=reader, book=book, started_at=at)


def stop_reading(
    session: ReadingSession, at: datetime
) -> AwaitingSummary | Rejected[StopRejection]:
    match session:
        case Reading():
            if at < session.started_at:
                return Rejected("reading_session_stopped_before_start")
            return AwaitingSummary(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=session.started_at,
                stopped_at=at,
            )
        case AwaitingSummary():
            if at == session.stopped_at:
                return session
            return Rejected("reading_session_not_reading")
        case Completed():
            return Rejected("reading_session_not_reading")
        case _:
            assert_never(session)


def complete_with_summary(
    session: ReadingSession, summary_id: SummaryId, text: str, at: datetime
) -> Completed | Rejected[SummaryRejection]:
    match session:
        case AwaitingSummary():
            parsed = parse_summary_text(text)
            if isinstance(parsed, Rejected):
                return parsed
            if at < session.stopped_at:
                return Rejected("summary_written_before_stop")
            return Completed(
                id=session.id,
                reader=session.reader,
                book=session.book,
                started_at=session.started_at,
                stopped_at=session.stopped_at,
                summary=Summary(id=summary_id, text=parsed, written_at=at),
            )
        case Completed():
            if text.strip() == session.summary.text and at == session.summary.written_at:
                return session
            return Rejected("reading_session_not_awaiting_summary")
        case Reading():
            return Rejected("reading_session_not_awaiting_summary")
        case _:
            assert_never(session)
