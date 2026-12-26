"""Whose books an account sees, and when a book can be deleted."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedCatalogue
from dogear_application.books import BookDetails, BookUseCases
from dogear_application.ports import PasswordHash
from dogear_application.reading import ReadingUseCases
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, Cover
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.rejection import Rejected

READER = Account(id=AccountId(UUID(int=101)), name=AccountName("Reader 101"), role="reader")
OTHER = Account(id=AccountId(UUID(int=102)), name=AccountName("Reader 102"), role="reader")
PARENT = Account(id=AccountId(UUID(int=103)), name=AccountName("Parent"), role="parent")
START = datetime(2026, 3, 1, 8, 0, tzinfo=UTC)
PICTURE = Cover(b"\xff\xd8\xff\xe0 a picture of a fox")


@pytest.fixture(autouse=True)
async def accounts_stored(with_readers: MemoryDatabase) -> None:
    async with with_readers.begin() as work:
        _ = await work.accounts.add(PARENT, PasswordHash("a hash"))


async def added(books: BookUseCases, adder: Account, title: str = "The Fox") -> Book:
    book = await books.add(adder.id, title, "en", 48)
    assert isinstance(book, Book)
    return book


def session(number: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=200 + number))


async def stopped(
    reading: ReadingUseCases, reader: Account, book: BookId, number: int, minutes: float = 1
) -> datetime:
    """A stopped reading session of this length, and the moment of its stop."""
    start = START + timedelta(hours=number)
    stop = start + timedelta(minutes=minutes)
    started = await reading.start(reader.id, session(number), book, start)
    assert not isinstance(started, Rejected)
    _ = await reading.stop(reader.id, session(number), stop)
    return stop


async def read(
    reading: ReadingUseCases, reader: Account, book: BookId, number: int, minutes: float = 1
) -> None:
    """A handed-in reading session."""
    stop = await stopped(reading, reader, book, number, minutes)
    view = await reading.submit_summary(reader.id, session(number), "A fox.", stop)
    assert not isinstance(view, Rejected)


async def is_stored(database: MemoryDatabase, number: int) -> bool:
    async with database.begin() as work:
        return await work.reading_sessions.read(session(number)) is not None


@pytest.mark.requirement("BOOK-016")
async def test_a_reader_sees_their_own_books_and_a_parent_every_book(books: BookUseCases) -> None:
    mine = await added(books, READER)
    theirs = await added(books, OTHER, "The Crow")

    assert await books.list_all(READER) == [mine]
    assert await books.list_all(OTHER) == [theirs]
    assert await books.list_all(PARENT) == [mine, theirs]


@pytest.mark.requirement("BOOK-016")
async def test_the_cover_of_anothers_book_is_unknown(
    books: BookUseCases, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers = {"1": PICTURE}
    book = await books.add(READER.id, "The Fox", "en", 48, BookDetails(cover_id="1"))
    assert isinstance(book, Book)

    assert await books.stored_cover(OTHER, book.id) == Rejected("book_cover_unknown")
    assert await books.stored_cover(READER, book.id) == PICTURE
    assert await books.stored_cover(PARENT, book.id) == PICTURE


@pytest.mark.requirement("BOOK-016")
async def test_anothers_book_is_neither_read_nor_finished(
    books: BookUseCases, reading: ReadingUseCases
) -> None:
    book = await added(books, READER)

    assert await reading.start(OTHER.id, session(1), book.id, START) == Rejected("book_unknown")
    assert await reading.finish_book(OTHER.id, book.id, START) == Rejected("book_unknown")
    assert await reading.finish_book(PARENT.id, book.id, START) is None
    assert not isinstance(await reading.start(PARENT.id, session(1), book.id, START), Rejected)


@pytest.mark.requirement("BOOK-017")
@pytest.mark.parametrize(
    "minutes",
    [
        pytest.param([3] * 10, id="ten sessions of thirty minutes in all"),
        pytest.param([30], id="thirty minutes"),
    ],
)
async def test_a_book_is_deleted_while_little_is_read_in_it(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase, minutes: list[int]
) -> None:
    book = await added(books, READER)
    for number, length in enumerate(minutes):
        await read(reading, READER, book.id, number, length)

    assert await books.delete(READER, book.id) is None

    assert await books.list_all(PARENT) == []
    assert not any([await is_stored(database, number) for number in range(len(minutes))])


@pytest.mark.requirement("BOOK-017")
@pytest.mark.parametrize(
    "minutes",
    [
        pytest.param([1] * 11, id="eleven sessions"),
        pytest.param([15, 16], id="over thirty minutes"),
    ],
)
async def test_a_book_with_more_read_in_it_stays_with_all_of_it(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase, minutes: list[int]
) -> None:
    book = await added(books, READER)
    for number, length in enumerate(minutes):
        await read(reading, READER, book.id, number, length)

    assert await books.delete(READER, book.id) == Rejected("book_read_too_much")

    assert await books.list_all(PARENT) == [book]
    assert all([await is_stored(database, number) for number in range(len(minutes))])


@pytest.mark.requirement("BOOK-017")
async def test_the_stated_time_of_a_forgotten_timer_counts(
    books: BookUseCases, reading: ReadingUseCases
) -> None:
    book = await added(books, READER)
    await read(reading, READER, book.id, 1, 90)
    assert await books.delete(READER, book.id) == Rejected("book_read_too_much")

    _ = await reading.state_reading_time(READER.id, session(1), 5)

    assert await books.delete(READER, book.id) is None


@pytest.mark.requirement("BOOK-017")
async def test_an_unfinished_session_does_not_count_and_is_deleted_for_good(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await added(books, READER)
    _ = await stopped(reading, READER, book.id, 1, 90)

    assert await books.delete(READER, book.id) is None

    assert not await is_stored(database, 1)
    again = await reading.start(READER.id, session(1), book.id, START)
    assert again == Rejected("reading_session_discarded")


@pytest.mark.requirement("BOOK-017")
async def test_anothers_book_cannot_be_deleted(books: BookUseCases) -> None:
    book = await added(books, READER)

    assert await books.delete(OTHER, book.id) == Rejected("book_unknown")
    assert await books.delete(OTHER, BookId(UUID(int=999))) == Rejected("book_unknown")
    assert await books.delete(PARENT, BookId(UUID(int=999))) == Rejected("book_unknown")
    assert await books.list_all(READER) == [book]


@pytest.mark.requirement("BOOK-017")
async def test_a_reader_who_shares_a_book_deletes_only_their_part(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await added(books, READER)
    # A book from before books had owners is linked to several accounts.
    database.link(book.id, OTHER.id)
    await read(reading, READER, book.id, 1)
    await read(reading, OTHER, book.id, 2, 45)

    assert await books.delete(READER, book.id) is None

    assert await books.list_all(READER) == []
    assert await books.list_all(OTHER) == [book]
    assert (await is_stored(database, 1), await is_stored(database, 2)) == (False, True)


@pytest.mark.requirement("BOOK-017")
async def test_a_parent_deletes_what_every_account_holds_of_a_book(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await added(books, READER)
    database.link(book.id, OTHER.id)
    await read(reading, READER, book.id, 1, 20)
    await read(reading, OTHER, book.id, 2, 20)
    # The limit holds for all that would be lost, not for each account.
    assert await books.delete(PARENT, book.id) == Rejected("book_read_too_much")

    _ = await reading.state_reading_time(OTHER.id, session(2), 10)

    assert await books.delete(PARENT, book.id) is None
    assert await books.list_all(PARENT) == []
    assert (await is_stored(database, 1), await is_stored(database, 2)) == (False, False)
