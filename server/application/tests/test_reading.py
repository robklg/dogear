from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import MemoryDatabase
from dogear_application.books import BookUseCases
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.reading import AwaitingSummary, Completed, CompletedWithoutSummary, Reading
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
SESSION = ReadingSessionId(UUID(int=201))
START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STOP = START + timedelta(minutes=20)
WRITTEN = STOP + timedelta(minutes=5)
TEXT = "A fox outwits a crow."


@pytest.fixture
async def book(books: BookUseCases, database: MemoryDatabase) -> BookId:
    added = await books.add(READER, "The Fox and the Crow", "en", 48)
    assert isinstance(added, Book)
    database.link(added.id, OTHER_READER)
    return added.id


async def completed(reading: ReadingUseCases, book: BookId) -> ReadingSessionView:
    _ = await reading.start(READER, SESSION, book, START)
    _ = await reading.stop(READER, SESSION, STOP)
    view = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)
    assert isinstance(view, ReadingSessionView)
    return view


async def test_a_started_reading_session_is_stored(reading: ReadingUseCases, book: BookId) -> None:
    started = await reading.start(READER, SESSION, book, START)

    expected = ReadingSessionView(
        Reading(id=SESSION, reader=READER, book=book, started_at=START, day=START.date())
    )
    assert started == expected
    assert await reading.get(READER, SESSION) == expected


async def test_a_reading_session_is_held_for_a_transition_and_not_for_a_read(
    reading: ReadingUseCases, book: BookId, database: MemoryDatabase
) -> None:
    _ = await reading.start(READER, SESSION, book, START)

    _ = await reading.get(READER, SESSION)
    held_by_a_read = database.held_sessions()
    _ = await reading.stop(READER, SESSION, STOP)
    held_by_a_transition = database.held_sessions()

    assert (held_by_a_read, held_by_a_transition) == ([], [SESSION])


async def test_a_reading_session_needs_a_known_book(reading: ReadingUseCases) -> None:
    started = await reading.start(READER, SESSION, BookId(UUID(int=999)), START)

    assert started == Rejected("book_unknown")


@pytest.mark.requirement("SES-003")
async def test_a_repeated_start_returns_the_recorded_session(
    reading: ReadingUseCases, book: BookId
) -> None:
    _ = await reading.start(READER, SESSION, book, START)
    stopped = await reading.stop(READER, SESSION, STOP)

    repeated = await reading.start(READER, SESSION, book, START)

    assert repeated == stopped


@pytest.mark.requirement("SES-003")
@pytest.mark.parametrize(
    ("reader", "at"), [(OTHER_READER, START), (READER, START + timedelta(seconds=1))]
)
async def test_a_start_with_a_used_identifier_and_other_content_is_refused(
    reading: ReadingUseCases, book: BookId, reader: AccountId, at: datetime
) -> None:
    _ = await reading.start(READER, SESSION, book, START)

    second = await reading.start(reader, SESSION, book, at)

    assert second == Rejected("reading_session_conflict")


@pytest.mark.requirement("SES-014")
async def test_a_start_records_the_goals_of_the_device_and_not_those_of_the_account(
    reading: ReadingUseCases, book: BookId, database: MemoryDatabase
) -> None:
    async with database.begin() as work:
        await work.accounts.set_goals(READER, ("reading_speed",))

    started = await reading.start(READER, SESSION, book, START, goals=["vocabulary"])

    assert isinstance(started, ReadingSessionView)
    assert started.session.goals == ("vocabulary",)


@pytest.mark.requirement("SES-014")
@pytest.mark.requirement("SES-003")
@pytest.mark.parametrize("again", [[], ["comprehension"]], ids=["none", "others"])
async def test_a_repeated_start_with_other_goals_is_confirmed_with_the_recorded_ones(
    reading: ReadingUseCases, book: BookId, again: list[Skill]
) -> None:
    started = await reading.start(READER, SESSION, book, START, goals=["vocabulary"])

    repeated = await reading.start(READER, SESSION, book, START, goals=again)

    assert repeated == started


@pytest.mark.requirement("SES-003")
async def test_a_start_with_a_used_identifier_and_an_unknown_book_names_the_book(
    reading: ReadingUseCases, book: BookId
) -> None:
    _ = await reading.start(READER, SESSION, book, START)

    second = await reading.start(READER, SESSION, BookId(UUID(int=999)), START)

    assert second == Rejected("book_unknown")


async def test_a_stop_repeated_after_the_summary_is_refused(
    reading: ReadingUseCases, book: BookId
) -> None:
    _ = await completed(reading, book)

    repeated = await reading.stop(READER, SESSION, STOP)

    assert repeated == Rejected("reading_session_not_reading")


async def test_a_stop_and_a_summary_complete_a_reading_session(
    reading: ReadingUseCases, book: BookId
) -> None:
    _ = await reading.start(READER, SESSION, book, START)

    stopped = await reading.stop(READER, SESSION, STOP)
    view = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    assert isinstance(stopped, ReadingSessionView)
    assert isinstance(stopped.session, AwaitingSummary)
    assert isinstance(view, ReadingSessionView)
    assert isinstance(view.session, Completed)
    assert view.session.summary.text == TEXT
    assert view.quiz is not None
    assert view.quiz.questions == []
    assert await reading.get(READER, SESSION) == view


async def test_a_refused_transition_changes_nothing(reading: ReadingUseCases, book: BookId) -> None:
    started = await reading.start(READER, SESSION, book, START)

    refused = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    assert refused == Rejected("reading_session_not_awaiting_summary")
    assert await reading.get(READER, SESSION) == started


@pytest.mark.requirement("SES-004")
async def test_a_reading_session_of_another_account_is_unknown(
    reading: ReadingUseCases, book: BookId
) -> None:
    _ = await reading.start(READER, SESSION, book, START)
    unknown = Rejected("reading_session_unknown")

    assert await reading.get(OTHER_READER, SESSION) == unknown
    assert await reading.stop(OTHER_READER, SESSION, STOP) == unknown
    assert await reading.submit_summary(OTHER_READER, SESSION, TEXT, WRITTEN) == unknown


async def test_a_reading_session_that_was_never_started_is_unknown(
    reading: ReadingUseCases,
) -> None:
    assert await reading.get(READER, SESSION) == Rejected("reading_session_unknown")


@pytest.mark.requirement("SES-006")
async def test_a_reading_session_is_listed_until_it_has_a_summary(
    reading: ReadingUseCases, book: BookId
) -> None:
    async def listed(reader: AccountId = READER) -> list[ReadingSessionId]:
        return [view.session.id for view in await reading.unfinished(reader)]

    before = await listed()
    _ = await reading.start(READER, SESSION, book, START)
    while_reading = await listed()
    _ = await reading.stop(READER, SESSION, STOP)
    stopped = await listed()
    of_another = await listed(OTHER_READER)
    _ = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    assert (before, while_reading, stopped) == ([], [SESSION], [SESSION])
    assert (of_another, await listed()) == ([], [])


@pytest.mark.requirement("SES-007")
@pytest.mark.parametrize("is_stopped", [False, True], ids=["reading", "awaiting a summary"])
async def test_a_discarded_reading_session_does_not_come_back(
    reading: ReadingUseCases, book: BookId, *, is_stopped: bool
) -> None:
    _ = await reading.start(READER, SESSION, book, START)
    if is_stopped:
        _ = await reading.stop(READER, SESSION, STOP)

    assert await reading.discard(READER, SESSION) is None
    assert await reading.discard(READER, SESSION) is None

    assert await reading.get(READER, SESSION) == Rejected("reading_session_unknown")
    assert await reading.unfinished(READER) == []
    assert await reading.start(READER, SESSION, book, START) == Rejected(
        "reading_session_discarded"
    )


@pytest.mark.requirement("SES-007")
async def test_a_start_that_arrives_after_its_discard_is_refused_also_without_its_book(
    reading: ReadingUseCases, book: BookId
) -> None:
    discarded = Rejected("reading_session_discarded")

    assert await reading.discard(READER, SESSION) is None

    assert await reading.start(READER, SESSION, book, START) == discarded
    assert await reading.start(READER, SESSION, BookId(UUID(int=999)), START) == discarded


@pytest.mark.requirement("SES-007")
async def test_a_reading_session_with_a_summary_is_not_discarded(
    reading: ReadingUseCases, book: BookId
) -> None:
    view = await completed(reading, book)

    assert await reading.discard(READER, SESSION) == Rejected("reading_session_completed")

    assert await reading.get(READER, SESSION) == view


@pytest.mark.requirement("SES-004")
@pytest.mark.requirement("SES-007")
async def test_a_reading_session_of_another_account_is_not_discarded(
    reading: ReadingUseCases, book: BookId
) -> None:
    started = await reading.start(READER, SESSION, book, START)

    assert await reading.discard(OTHER_READER, SESSION) == Rejected("reading_session_unknown")

    assert await reading.get(READER, SESSION) == started


@pytest.mark.requirement("ASM-002")
async def test_a_stored_summary_has_a_pending_assessment(
    reading: ReadingUseCases, book: BookId, database: MemoryDatabase
) -> None:
    view = await completed(reading, book)

    assert isinstance(view.session, Completed)
    assert database.pending_assessments() == [SESSION]


@pytest.mark.requirement("ASM-002")
async def test_a_repeated_summary_queues_no_second_assessment(
    reading: ReadingUseCases, book: BookId, database: MemoryDatabase
) -> None:
    view = await completed(reading, book)

    repeated = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    assert repeated == view
    assert database.pending_assessments() == [SESSION]


async def handed_in(reading: ReadingUseCases, book: BookId) -> ReadingSessionView:
    _ = await reading.start(READER, SESSION, book, START)
    _ = await reading.stop(READER, SESSION, STOP)
    view = await reading.complete_without_summary(READER, SESSION, WRITTEN)
    assert isinstance(view, ReadingSessionView)
    return view


@pytest.mark.requirement("SES-008")
async def test_a_stopped_reading_session_is_handed_in_without_a_summary(
    reading: ReadingUseCases, book: BookId, database: MemoryDatabase
) -> None:
    view = await handed_in(reading, book)

    assert isinstance(view.session, CompletedWithoutSummary)
    assert view.session.completed_at == WRITTEN
    assert await reading.get(READER, SESSION) == view
    assert database.pending_assessments() == [SESSION]


@pytest.mark.requirement("SES-003")
async def test_a_repeated_hand_in_without_a_summary_changes_nothing(
    reading: ReadingUseCases, book: BookId
) -> None:
    view = await handed_in(reading, book)

    assert await reading.complete_without_summary(READER, SESSION, WRITTEN) == view


@pytest.mark.requirement("SES-022")
async def test_a_summary_takes_the_place_of_a_hand_in_without_one(
    reading: ReadingUseCases, book: BookId
) -> None:
    before = await handed_in(reading, book)

    added = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    assert isinstance(added, ReadingSessionView)
    assert isinstance(added.session, Completed)
    assert added.session.summary.text == TEXT
    assert isinstance(before.session, CompletedWithoutSummary)
    assert added.session.stopped_at == before.session.stopped_at
    assert await reading.get(READER, SESSION) == added
    assert await reading.unfinished(READER) == []


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("SES-003")
async def test_after_a_summary_took_its_place_the_empty_hand_in_is_refused(
    reading: ReadingUseCases, book: BookId
) -> None:
    before = await handed_in(reading, book)
    assert await reading.complete_without_summary(READER, SESSION, WRITTEN) == before
    added = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)

    repeated = await reading.submit_summary(READER, SESSION, TEXT, WRITTEN)
    other = await reading.submit_summary(READER, SESSION, "A crow sings.", WRITTEN)
    empty = await reading.complete_without_summary(READER, SESSION, WRITTEN)

    assert repeated == added
    assert other == empty == Rejected("reading_session_not_awaiting_summary")
    assert await reading.get(READER, SESSION) == added


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("SES-004")
async def test_another_account_adds_no_summary(reading: ReadingUseCases, book: BookId) -> None:
    before = await handed_in(reading, book)

    refused = await reading.submit_summary(OTHER_READER, SESSION, TEXT, WRITTEN)

    assert refused == Rejected("reading_session_unknown")
    assert await reading.get(READER, SESSION) == before


@pytest.mark.requirement("SES-008")
async def test_a_reading_session_with_a_summary_is_not_handed_in_without_one(
    reading: ReadingUseCases, book: BookId
) -> None:
    view = await completed(reading, book)

    refused = await reading.complete_without_summary(READER, SESSION, WRITTEN)

    assert refused == Rejected("reading_session_not_awaiting_summary")
    assert await reading.get(READER, SESSION) == view


@pytest.mark.requirement("SES-002")
@pytest.mark.requirement("SES-004")
async def test_a_refused_hand_in_changes_nothing(reading: ReadingUseCases, book: BookId) -> None:
    _ = await reading.start(READER, SESSION, book, START)
    stopped = await reading.stop(READER, SESSION, STOP)

    early = await reading.complete_without_summary(READER, SESSION, STOP - timedelta(seconds=1))
    foreign = await reading.complete_without_summary(OTHER_READER, SESSION, WRITTEN)

    assert early == Rejected("reading_session_completed_before_stop")
    assert foreign == Rejected("reading_session_unknown")
    assert await reading.get(READER, SESSION) == stopped


@pytest.mark.requirement("SES-006")
@pytest.mark.requirement("SES-007")
async def test_a_reading_session_without_a_summary_is_finished(
    reading: ReadingUseCases, book: BookId
) -> None:
    view = await handed_in(reading, book)

    assert await reading.unfinished(READER) == []
    assert await reading.discard(READER, SESSION) == Rejected("reading_session_completed")
    assert await reading.get(READER, SESSION) == view
