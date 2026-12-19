"""What holds for PostgreSQL only: the migrations and the locks between units of work."""

from datetime import UTC, datetime
from uuid import UUID

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from dogear_adapters.postgres.schema import metadata
from dogear_adapters.postgres.storage import PostgresDatabase
from dogear_application.ports import PasswordHash
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, BookTitle
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, SummaryId
from dogear_domain.language import Language
from dogear_domain.reading import AwaitingSummary, Completed, Reading, Summary, SummaryText

NOW = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
ACCOUNT = Account(id=AccountId(UUID(int=1)), name=AccountName("Bookworm"), role="reader")
BOOK = Book(
    id=BookId(UUID(int=2)),
    title=BookTitle("The Fox and the Crow"),
    language=Language("en"),
    page_count=None,
)


def completed(number: int) -> Completed:
    return Completed(
        id=ReadingSessionId(UUID(int=number)),
        reader=ACCOUNT.id,
        book=BOOK.id,
        started_at=NOW,
        stopped_at=NOW,
        summary=Summary(
            id=SummaryId(UUID(int=100 + number)),
            text=SummaryText(f"Summary {number}."),
            written_at=NOW,
        ),
    )


def test_the_migrations_create_the_declared_schema(database_url: str) -> None:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        in_step = not compare_metadata(MigrationContext.configure(connection), metadata)
    engine.dispose()

    assert in_step


@pytest.mark.requirement("ASM-004")
async def test_a_held_assessment_is_given_to_no_other_unit_of_work(
    postgres: PostgresDatabase,
) -> None:
    sessions = [completed(1), completed(2)]
    async with postgres.begin() as work:
        _ = await work.accounts.add(ACCOUNT, PasswordHash("a hash"))
        await work.books.add(BOOK, NOW)
        for session in sessions:
            reading = Reading(
                id=session.id, reader=session.reader, book=session.book, started_at=NOW
            )
            _ = await work.reading_sessions.add(reading)
            await work.reading_sessions.record_stop(
                AwaitingSummary(
                    id=session.id,
                    reader=session.reader,
                    book=session.book,
                    started_at=NOW,
                    stopped_at=NOW,
                )
            )
            await work.reading_sessions.record_summary(session)
            await work.assessments.enqueue(session.summary.id, NOW)

    async with postgres.begin() as first, postgres.begin() as second, postgres.begin() as third:
        held = await first.assessments.claim(NOW)
        other = await second.assessments.claim(NOW)
        none_left = await third.assessments.claim(NOW)

    assert held is not None
    assert other is not None
    assert {held.summary, other.summary} == {session.summary.id for session in sessions}
    assert none_left is None
