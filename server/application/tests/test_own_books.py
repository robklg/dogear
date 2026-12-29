"""Whose books an account sees, and when a book can be deleted."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedCatalogue, ScriptedReteller
from dogear_application.bookmarks import BookmarkUseCases
from dogear_application.books import BookDetails, BookUseCases
from dogear_application.ports import PasswordHash
from dogear_application.reading import ReadingUseCases
from dogear_application.statistics import StatisticsUseCases
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book, Cover
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.reading import GivenInterval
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


@pytest.fixture
def reteller() -> ScriptedReteller:
    return ScriptedReteller()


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


async def listed(books: BookUseCases, account: Account) -> list[Book]:
    return [each.book for each in await books.list_all(account)]


async def belonging(books: BookUseCases, account: Account) -> list[tuple[str, ...] | None]:
    """Whose each book is, as the account is told it."""
    return [each.belongs_to for each in await books.list_all(account)]


async def unlinked(database: MemoryDatabase, book: BookId, account: Account) -> None:
    async with database.begin() as work:
        await work.books.unlink(book, account.id)


@pytest.mark.requirement("BOOK-016")
async def test_a_reader_sees_their_own_books_and_a_parent_every_book(books: BookUseCases) -> None:
    mine = await added(books, READER)
    theirs = await added(books, OTHER, "The Crow")

    assert await listed(books, READER) == [mine]
    assert await listed(books, OTHER) == [theirs]
    assert await listed(books, PARENT) == [mine, theirs]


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
    assert await reading.finish_book(PARENT.id, book.id, START) == Rejected("book_not_owned")
    refused = await reading.start(PARENT.id, session(1), book.id, START)
    assert refused == Rejected("book_not_owned")


@pytest.mark.requirement("BOOK-016")
async def test_a_parent_records_nothing_in_the_book_of_a_reader(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await added(books, READER)

    _ = await reading.start(PARENT.id, session(1), book.id, START)
    _ = await reading.finish_book(PARENT.id, book.id, START)

    assert not await is_stored(database, 1)
    async with database.begin() as work:
        assert list(await work.pages.all_finishes(PARENT.id)) == []


@pytest.mark.requirement("BOOK-016")
@pytest.mark.parametrize("shared", [False, True], ids=["own book", "book of both"])
async def test_a_parent_reads_and_finishes_a_book_of_their_own(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase, *, shared: bool
) -> None:
    book = await added(books, READER if shared else PARENT)
    if shared:
        database.link(book.id, PARENT.id)

    assert not isinstance(await reading.start(PARENT.id, session(1), book.id, START), Rejected)
    assert await reading.finish_book(PARENT.id, book.id, START) is None


@pytest.mark.requirement("BOOK-016")
async def test_a_book_that_is_not_seen_stays_unknown(
    books: BookUseCases, reading: ReadingUseCases
) -> None:
    theirs = await added(books, OTHER)
    missing = BookId(UUID(int=999))

    assert await reading.start(READER.id, session(1), theirs.id, START) == Rejected("book_unknown")
    assert await reading.finish_book(READER.id, theirs.id, START) == Rejected("book_unknown")
    assert await reading.start(PARENT.id, session(2), missing, START) == Rejected("book_unknown")
    assert await reading.finish_book(PARENT.id, missing, START) == Rejected("book_unknown")


async def recorded_before_the_book_left(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> Book:
    """A running reading session of the parent in a book that is no longer theirs."""
    book = await added(books, READER)
    database.link(book.id, PARENT.id)
    started = await reading.start(PARENT.id, session(1), book.id, START)
    assert not isinstance(started, Rejected)
    await unlinked(database, book.id, PARENT)
    return book


@pytest.mark.requirement("BOOK-016")
async def test_a_recorded_start_is_answered_again_in_a_book_of_another(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await recorded_before_the_book_left(books, reading, database)

    repeated = await reading.start(PARENT.id, session(1), book.id, START)
    other = await reading.start(PARENT.id, session(1), book.id, START + timedelta(minutes=1))

    assert not isinstance(repeated, Rejected)
    assert repeated.session.started_at == START
    assert other == Rejected("book_not_owned")


@pytest.mark.requirement("BOOK-016")
async def test_a_recorded_session_in_a_book_of_another_goes_on(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    _ = await recorded_before_the_book_left(books, reading, database)
    stop = START + timedelta(minutes=5)
    again = stop + timedelta(minutes=1)

    stopped_once = await reading.stop(PARENT.id, session(1), stop)
    read_on = await reading.record_timer(
        PARENT.id, session(1), [GivenInterval(START, stop), GivenInterval(again, None)]
    )
    handed_in = await reading.submit_summary(
        PARENT.id, session(1), "A fox.", again + timedelta(minutes=5)
    )

    assert not isinstance(stopped_once, Rejected)
    assert not isinstance(read_on, Rejected)
    assert not isinstance(handed_in, Rejected)


@pytest.mark.requirement("BOOK-016", "SES-007")
async def test_a_recorded_session_in_a_book_of_another_can_be_discarded(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await recorded_before_the_book_left(books, reading, database)

    assert await reading.discard(PARENT.id, session(1)) is None

    assert not await is_stored(database, 1)
    again = await reading.start(PARENT.id, session(1), book.id, START)
    assert again == Rejected("reading_session_discarded")


@pytest.mark.requirement("BOOK-016")
async def test_what_a_parent_read_in_the_book_of_a_reader_stays_there(
    books: BookUseCases,
    reading: ReadingUseCases,
    database: MemoryDatabase,
    reteller: ScriptedReteller,
) -> None:
    book = await added(books, READER)
    database.link(book.id, PARENT.id)
    await read(reading, PARENT, book.id, 1, 5)
    await unlinked(database, book.id, PARENT)
    own = await added(books, PARENT)
    statistics = StatisticsUseCases(database)

    bookmarks = await BookmarkUseCases(database, reteller).of_reader(PARENT.id)
    over_time = await statistics.over_time(PARENT)
    at_the_book = await statistics.book_progress(PARENT, book.id)
    at_the_copy = await statistics.book_progress(PARENT, own.id)

    assert [each.session.book for each in bookmarks] == [book.id]
    assert [each.book for each in over_time] == [book.id]
    assert not isinstance(at_the_book, Rejected)
    assert {each.key: each.value for each in at_the_book}["reading_sessions"] == 1
    assert not isinstance(at_the_copy, Rejected)
    assert {each.key: each.value for each in at_the_copy}["reading_sessions"] == 0
    assert own.id not in {each.session.book for each in bookmarks}


@pytest.mark.requirement("BOOK-018")
async def test_a_parent_is_told_whose_each_other_book_is(
    books: BookUseCases, database: MemoryDatabase
) -> None:
    _ = await added(books, READER)
    _ = await added(books, PARENT)
    both = await added(books, READER)
    database.link(both.id, PARENT.id)

    assert await belonging(books, PARENT) == [("Reader 101",), None, None]


@pytest.mark.requirement("BOOK-018")
async def test_every_account_of_a_book_is_named_by_name(
    books: BookUseCases, database: MemoryDatabase
) -> None:
    shared = await added(books, OTHER)
    database.link(shared.id, READER.id)
    left = await added(books, READER)
    await unlinked(database, left.id, READER)

    assert await belonging(books, PARENT) == [("Reader 101", "Reader 102"), ()]


@pytest.mark.requirement("BOOK-018", "ACC-007")
async def test_a_reader_is_told_of_no_other_account(
    books: BookUseCases, database: MemoryDatabase
) -> None:
    _ = await added(books, READER)
    shared = await added(books, OTHER)
    database.link(shared.id, READER.id)

    assert await belonging(books, READER) == [None, None]


@pytest.mark.requirement("BOOK-017")
async def test_a_parent_who_deletes_their_copy_leaves_the_book_of_the_reader(
    books: BookUseCases, reading: ReadingUseCases, database: MemoryDatabase
) -> None:
    book = await added(books, READER)
    own = await added(books, PARENT)
    await read(reading, READER, book.id, 1)

    assert await books.delete(PARENT, own.id) is None

    assert await listed(books, READER) == [book]
    assert await is_stored(database, 1)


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

    assert await listed(books, PARENT) == []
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

    assert await listed(books, PARENT) == [book]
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
    assert await listed(books, READER) == [book]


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

    assert await listed(books, READER) == []
    assert await listed(books, OTHER) == [book]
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
    assert await listed(books, PARENT) == []
    assert (await is_stored(database, 1), await is_stored(database, 2)) == (False, False)
