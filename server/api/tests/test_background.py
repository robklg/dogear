import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_api.background import assess_pending_summaries
from dogear_api.composition import Wiring
from dogear_application.reading import ReadingSessionView
from dogear_domain.accounts import Account
from dogear_domain.books import Book
from dogear_domain.identifiers import ReadingSessionId

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
SESSION = ReadingSessionId(UUID(int=201))


@pytest.mark.requirement("ASM-002")
async def test_a_pending_summary_is_assessed_in_the_background(wiring: Wiring) -> None:
    account = await wiring.accounts.create("Bookworm", "reader", "open sesame")
    book = await wiring.books.add("The Fox and the Crow", "en", None)
    assert isinstance(account, Account)
    assert isinstance(book, Book)
    _ = await wiring.reading.start(account.id, SESSION, book.id, START)
    _ = await wiring.reading.stop(account.id, SESSION, START + timedelta(minutes=20))
    _ = await wiring.reading.submit_summary(
        account.id, SESSION, "A fox outwits a crow.", START + timedelta(minutes=25)
    )

    task = asyncio.create_task(assess_pending_summaries(wiring.assessment, idle_seconds=0.001))
    view = await wiring.reading.get(account.id, SESSION)
    for _attempt in range(1000):
        if isinstance(view, ReadingSessionView) and view.assessment is not None:
            break
        await asyncio.sleep(0.001)
        view = await wiring.reading.get(account.id, SESSION)
    _ = task.cancel()

    assert isinstance(view, ReadingSessionView)
    assert view.assessment is not None
