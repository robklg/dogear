"""Challenges through the use cases, on the fakes."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TypedDict, Unpack
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedHardWordFinder,
    ScriptedPageReader,
    SequentialIdentifiers,
)
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.challenges import ChallengeUseCases, ChallengeView
from dogear_application.ports import PasswordHash, ReadPages
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.rewards import RewardUseCases
from dogear_application.statistics import StatisticsUseCases
from dogear_application.words import WordUseCases
from dogear_derived.challenges import chosen, may_be_due
from dogear_domain.accounts import Account, AccountName
from dogear_domain.books import Book
from dogear_domain.challenges import ChallengeChoice, ChallengeKind
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
)
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill
from dogear_domain.words import Way

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PARENT = AccountId(UUID(int=103))
PHOTO = b"\xff\xd8\xff\xe0 a page"
FIRST_DAY = date(2026, 1, 1)
WORDS = ("flattery", "morsel", "perch", "beak", "branch")
STORY = " ".join(f"The crow held the {word}." for word in WORDS)


def day(number: int) -> date:
    return FIRST_DAY + timedelta(days=number)


def moment(number: int, hour: int = 12) -> datetime:
    return datetime(2026, 1, 1, hour, tzinfo=UTC) + timedelta(days=number)


def page_of(words: int) -> str:
    return f"{STORY} " + "so " * (words - len(STORY.split()))


def drawn(
    after: int,
    kind: ChallengeKind = "weekly_reading_time",
    candidates: Sequence[ChallengeKind] = ("weekly_reading_time",),
    reader: AccountId = READER,
) -> int:
    """The first day from this one on that is drawn, and whose draw takes the kind."""
    return next(
        number
        for number in range(after, after + 300)
        if may_be_due(reader, day(number), None, ())
        and chosen(reader, day(number), candidates, None) == kind
    )


def undrawn(after: int) -> int:
    return next(
        number
        for number in range(after, after + 300)
        if not may_be_due(READER, day(number), None, ())
    )


class ReadOptions(TypedDict, total=False):
    """How a reading session of `App.read` differs from the usual one."""

    minutes: int
    words: int
    named: Sequence[str]
    hour: int
    reader: AccountId
    # How many days after its start the reading session reaches the core server.
    arrives_after: int
    # How many questions, the first ones, are answered wrong or not at all.
    wrong: int
    unanswered: int


@dataclass(frozen=True, slots=True)
class App:
    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    challenges: ChallengeUseCases
    rewards: RewardUseCases
    database: MemoryDatabase
    page_reader: ScriptedPageReader
    clock: FixedClock

    async def account(self, account: AccountId = READER) -> Account:
        async with self.database.begin() as work:
            found = await work.accounts.account(account)
        assert found is not None
        return found

    async def set_goals(self, *goals: Skill, account: AccountId = READER) -> None:
        async with self.database.begin() as work:
            await work.accounts.set_goals(account, goals)

    async def add_book(self, account: AccountId = READER) -> BookId:
        self.clock.moment = moment(0)
        book = await self.books.add(account, "The Fox and the Crow", "en", 48)
        assert isinstance(book, Book)
        return book.id

    async def read(self, book: BookId, on: int, **options: Unpack[ReadOptions]) -> ReadingSessionId:
        """A handed-in reading session with a photo where it has words, its questions answered."""
        minutes, words = options.get("minutes", 20), options.get("words", 0)
        named = options.get("named")
        hour, reader = options.get("hour", 9), options.get("reader", READER)
        session = ReadingSessionId(UUID(int=1000 + on * 100 + hour + reader.int * 100_000))
        start = moment(on, hour)
        arrival = timedelta(days=options.get("arrives_after", 0), hours=1)
        self.clock.moment = start + arrival
        goals = (await self.account(reader)).goals
        _ = await self.reading.start(reader, session, book, start, goals=goals)
        stop = start + timedelta(minutes=minutes)
        _ = await self.reading.stop(reader, session, stop)
        if words:
            page = ReadPage(number=12, text=page_of(words), framing="whole", legibility="clear")
            self.page_reader.answer = ReadPages(pages=[page], model="a-model")
            scan = ScanId(UUID(int=session.int * 1000))
            assert not isinstance(
                await self.reading.scan(reader, session, scan, PHOTO, stop), Rejected
            )
        given: list[tuple[str, Way]] | None = None
        if named is not None:
            given = [(word, "typed") for word in named]
        _ = await self.reading.complete_without_summary(reader, session, stop, given)
        assert await self.reading.pages_complete(reader, session, "en") is None
        if words:
            _ = await self.assessment.assess_next()
            view = await self.reading.get(reader, session)
            assert isinstance(view, ReadingSessionView)
            assert view.quiz is not None
            wrong = options.get("wrong", 0)
            for number, state in enumerate(view.quiz.questions):
                if number >= options.get("unanswered", 0):
                    right = state.question.right
                    option = (right + 1) % 3 if number < wrong else right
                    _ = await self.reading.answer(reader, session, state.question.id, option)
        return session

    async def of_day(self, on: int, account: AccountId = READER) -> ChallengeView | None:
        self.clock.moment = moment(on)
        return await self.challenges.of_day(await self.account(account), day(on))

    async def offered(self, on: int, account: AccountId = READER) -> ChallengeView:
        found = await self.of_day(on, account)
        assert found is not None
        assert found.state == "offered"
        return found

    async def answer(
        self,
        challenge: ChallengeId,
        choice: ChallengeChoice,
        on: int,
        *,
        hour: int = 12,
        account: AccountId = READER,
    ) -> object:
        self.clock.moment = moment(on, hour)
        return await self.challenges.answer(
            await self.account(account), challenge, choice, moment(on, hour)
        )

    async def answer_word(
        self, challenge: ChallengeId, question: QuestionId, option: int, on: int
    ) -> object:
        self.clock.moment = moment(on, 13)
        return await self.challenges.answer_question(
            await self.account(), challenge, question, option
        )

    async def balance(self, account: AccountId = READER) -> int:
        return await self.rewards.balance(await self.account(account))


@pytest.fixture
def use_cases(
    books: BookUseCases, reading: ReadingUseCases, assessment: AssessmentUseCases
) -> tuple[BookUseCases, ReadingUseCases, AssessmentUseCases]:
    return books, reading, assessment


@pytest.fixture
def app(
    use_cases: tuple[BookUseCases, ReadingUseCases, AssessmentUseCases],
    database: MemoryDatabase,
    page_reader: ScriptedPageReader,
    clock: FixedClock,
    identifiers: SequentialIdentifiers,
) -> App:
    challenges = ChallengeUseCases(database, clock, identifiers)
    rewards = RewardUseCases(database)
    return App(*use_cases, challenges, rewards, database, page_reader, clock)


def stored(app: App) -> int:
    return len(app.database.state.offers)


async def a_week_of_reading(app: App, minutes: int = 100) -> BookId:
    """One reading session on day 0, so the usual week has these minutes."""
    book = await app.add_book()
    _ = await app.read(book, 0, minutes=minutes)
    return book


async def offered_week(app: App) -> tuple[BookId, ChallengeView, int]:
    book = await a_week_of_reading(app)
    on = drawn(7)
    return book, await app.offered(on), on


@pytest.mark.requirement("CHAL-003", "CHAL-010")
async def test_an_offer_is_made_on_a_drawn_day_a_week_after_the_first_reading_session(
    app: App,
) -> None:
    _ = await a_week_of_reading(app)

    assert await app.of_day(undrawn(7)) is None
    assert stored(app) == 0

    on = drawn(7)
    found = await app.offered(on)
    again = await app.offered(on)

    assert again.offer == found.offer
    assert stored(app) == 1
    assert (found.offer.kind, found.offer.target, found.offer.usual) == (
        "weekly_reading_time",
        125,
        100,
    )
    assert (found.points, found.last_day, found.progress) == (40, day(on + 6), None)


@pytest.mark.requirement("CHAL-003")
async def test_a_reader_without_a_reading_session_gets_no_offer(app: App) -> None:
    assert await app.of_day(drawn(7)) is None
    assert stored(app) == 0


@pytest.mark.requirement("CHAL-001")
async def test_an_offer_keeps_its_numbers_whatever_the_reader_reads_later(app: App) -> None:
    book, found, on = await offered_week(app)

    _ = await app.read(book, on, minutes=200)
    later = await app.offered(on + 1)

    assert later.offer == found.offer


@pytest.mark.requirement("CHAL-008", "CHAL-009", "SCORE-005")
async def test_a_week_that_is_met_adds_its_points_and_changes_no_score(app: App) -> None:
    book, found, on = await offered_week(app)
    _ = await app.answer(found.offer.id, "accepted", on)
    before = await app.balance()

    session = await app.read(book, on + 1, minutes=124)
    running = await app.of_day(on + 1)
    short = await app.balance()
    _ = await app.read(book, on + 2, minutes=1)
    met = await app.of_day(on + 2)

    assert running is not None
    assert (running.state, running.progress) == ("accepted", 124)
    assert met is not None
    assert (met.state, met.progress, met.last_day) == ("met", 125, day(on + 6))
    view = await app.reading.get(READER, session)
    assert isinstance(view, ReadingSessionView)
    assert view.quiz is not None
    assert view.quiz.score is not None
    assert short - before == view.quiz.score.points
    # The minute of the last reading session earns two points beside the forty.
    assert await app.balance() - short == 40 + 2


@pytest.mark.requirement("CHAL-008")
async def test_a_reading_session_that_arrives_late_counts_on_its_day(app: App) -> None:
    book, found, on = await offered_week(app)
    _ = await app.answer(found.offer.id, "accepted", on)

    missed = await app.of_day(undrawn(on + 7))
    _ = await app.read(book, on + 1, minutes=130, arrives_after=10)
    later = await app.of_day(on + 11)

    assert missed is None
    assert later is not None
    assert later.state == "met"
    assert await app.balance() > 40


@pytest.mark.requirement("CHAL-011", "SCORE-005")
async def test_a_missed_challenge_is_not_told_and_costs_nothing(app: App) -> None:
    _, found, on = await offered_week(app)
    before = await app.balance()

    _ = await app.answer(found.offer.id, "accepted", on)

    assert await app.of_day(undrawn(on + 7)) is None
    assert await app.balance() == before


@pytest.mark.requirement("CHAL-002", "CHAL-011")
async def test_a_postponed_offer_returns_the_next_day_and_a_skipped_one_never(app: App) -> None:
    _, found, on = await offered_week(app)

    assert await app.answer(found.offer.id, "postponed", on) is None
    assert await app.of_day(on) is None
    assert (await app.offered(on + 1)).offer == found.offer

    assert await app.answer(found.offer.id, "skipped", on + 1) is None
    assert await app.of_day(on + 2) is None
    assert await app.answer(found.offer.id, "skipped", on + 2) is None
    assert await app.answer(found.offer.id, "accepted", on + 2) == Rejected("challenge_answered")


@pytest.mark.requirement("CHAL-011")
async def test_an_acceptance_after_a_postponement_on_the_same_day_is_told(app: App) -> None:
    _, found, on = await offered_week(app)
    _ = await app.answer(found.offer.id, "postponed", on, hour=10)

    accepted = await app.answer(found.offer.id, "accepted", on, hour=11)

    assert isinstance(accepted, ChallengeView)
    assert accepted.state == "accepted"
    told = await app.of_day(on)
    assert told is not None
    assert told.state == "accepted"


@pytest.mark.requirement("CHAL-012")
async def test_an_account_does_not_answer_the_challenge_of_another(app: App) -> None:
    _, found, on = await offered_week(app)

    answered = await app.answer(found.offer.id, "accepted", on, account=OTHER_READER)
    unknown = await app.answer(ChallengeId(UUID(int=9)), "accepted", on)
    question = await app.challenges.answer_question(
        await app.account(OTHER_READER), found.offer.id, QuestionId(UUID(int=9)), 0
    )

    assert answered == unknown == question == Rejected("challenge_unknown")
    assert app.database.state.challenge_answers == {}


@pytest.mark.requirement("CHAL-002")
@pytest.mark.parametrize("late", [7, 20])
async def test_a_late_acceptance_without_a_newer_offer_runs_from_its_own_day(
    app: App, late: int
) -> None:
    _, found, on = await offered_week(app)

    accepted = await app.answer(found.offer.id, "accepted", on + late)

    assert isinstance(accepted, ChallengeView)
    assert (accepted.state, accepted.last_day) == ("accepted", day(on + late + 6))
    told = await app.of_day(on + late + 1)
    assert told is not None
    assert (told.offer, told.state) == (found.offer, "accepted")


@pytest.mark.requirement("CHAL-002", "CHAL-003")
async def test_the_next_offer_waits_for_the_end_of_a_late_run(app: App) -> None:
    _, found, on = await offered_week(app)
    _ = await app.answer(found.offer.id, "accepted", on + 20)

    for later in range(on + 21, on + 27):
        told = await app.of_day(later)
        assert told is not None
        assert told.offer == found.offer


@pytest.mark.requirement("CHAL-002")
@pytest.mark.parametrize("choice", ["accepted", "postponed", "skipped"])
async def test_an_answer_after_a_newer_offer_is_refused(app: App, choice: ChallengeChoice) -> None:
    _, found, on = await offered_week(app)
    newer = drawn(on + 7)
    assert (await app.offered(newer)).offer != found.offer

    answered = await app.answer(found.offer.id, choice, newer)

    assert answered == Rejected("challenge_replaced")
    assert app.database.state.challenge_answers == {}


@pytest.mark.requirement("CHAL-002")
async def test_a_repeated_acceptance_after_a_newer_offer_gives_the_recorded_state(
    app: App,
) -> None:
    _, found, on = await offered_week(app)
    _ = await app.answer(found.offer.id, "accepted", on)
    newer = drawn(on + 7)
    _ = await app.offered(newer)

    again = await app.answer(found.offer.id, "accepted", on)

    assert isinstance(again, ChallengeView)
    assert (again.offer, again.state) == (found.offer, "accepted")


@pytest.mark.requirement("CHAL-013")
@pytest.mark.parametrize(("off", "made"), [(-2, 0), (-1, 1), (1, 1), (2, 0), (365, 0)])
async def test_only_a_day_close_to_that_of_the_core_server_makes_an_offer(
    app: App, off: int, made: int
) -> None:
    _ = await a_week_of_reading(app)
    on = drawn(10)
    app.clock.moment = moment(on - off)

    _ = await app.challenges.of_day(await app.account(), day(on))

    assert stored(app) == made


@pytest.mark.requirement("CHAL-013")
async def test_an_answer_of_a_wrong_clock_gets_the_moment_of_the_core_server(app: App) -> None:
    _, found, on = await offered_week(app)
    app.clock.moment = moment(on, 15)

    answered = await app.challenges.answer(
        await app.account(), found.offer.id, "accepted", moment(on + 365)
    )

    assert isinstance(answered, ChallengeView)
    assert answered.last_day == day(on + 6)
    (answer,) = app.database.state.challenge_answers[found.offer.id]
    assert (answer.answered_at, answer.day) == (moment(on, 15), day(on))
    assert (await app.offered(drawn(on + 7))).offer != found.offer


async def measured_book(app: App) -> BookId:
    """A book with three reading sessions of 100 words a minute, understood."""
    await app.set_goals("reading_speed")
    book = await app.add_book()
    for number in range(3):
        _ = await app.read(book, number, minutes=5, words=500)
    return book


KINDS_OF_SPEED: tuple[ChallengeKind, ...] = ("reading_speed", "weekly_reading_time")


async def offered_speed(app: App) -> tuple[BookId, ChallengeView, int]:
    book = await measured_book(app)
    on = drawn(10, "reading_speed", KINDS_OF_SPEED)
    return book, await app.offered(on), on


@pytest.mark.requirement("CHAL-005", "CHAL-009")
async def test_a_speed_of_the_book_is_asked_and_met_by_one_reading_session(app: App) -> None:
    book, found, on = await offered_speed(app)
    assert (found.offer.kind, found.offer.target, found.offer.usual, found.offer.book) == (
        "reading_speed",
        115,
        100,
        book,
    )
    _ = await app.answer(found.offer.id, "accepted", on)

    _ = await app.read(book, on + 1, minutes=5, words=570, hour=13)
    short = await app.of_day(on + 1)
    before = await app.balance()
    _ = await app.read(book, on + 2, minutes=5, words=575)
    met = await app.of_day(on + 2)
    after = await app.balance()

    assert short is not None
    assert (short.state, short.progress) == ("accepted", 114)
    assert met is not None
    assert (met.state, met.progress) == ("met", 115)
    # Ten for the reading time, three right answers and the challenge.
    assert after - before == 10 + 3 + 30


@pytest.mark.requirement("CHAL-005")
async def test_a_speed_counts_only_with_the_basic_questions_passed(app: App) -> None:
    book, found, on = await offered_speed(app)
    _ = await app.answer(found.offer.id, "accepted", on)

    _ = await app.read(book, on + 1, minutes=5, words=600, wrong=2)
    misunderstood = await app.of_day(on + 1)
    session = await app.read(book, on + 2, minutes=5, words=600, unanswered=1)
    open_still = await app.of_day(on + 2)
    # The last answer comes after the run.
    app.clock.moment = moment(on + 8)
    view = await app.reading.get(READER, session)
    assert isinstance(view, ReadingSessionView)
    assert view.quiz is not None
    left = view.quiz.questions[0].question
    _ = await app.reading.answer(READER, session, left.id, left.right)
    met = await app.of_day(on + 8)

    assert misunderstood is not None
    assert (misunderstood.state, misunderstood.progress) == ("accepted", None)
    assert open_still is not None
    assert (open_still.state, open_still.progress) == ("accepted", None)
    assert met is not None
    assert (met.state, met.progress) == ("met", 120)


@pytest.mark.requirement("CHAL-005")
async def test_a_finished_book_gives_no_speed(app: App) -> None:
    book = await measured_book(app)
    app.clock.moment = moment(4)
    assert await app.reading.finish_book(READER, book, moment(4)) is None

    found = await app.of_day(drawn(10, "reading_speed", KINDS_OF_SPEED))

    assert found is not None
    assert found.offer.kind == "weekly_reading_time"


@pytest.mark.requirement("CHAL-014", "SCORE-005")
@pytest.mark.parametrize("kept_by_another", [False, True])
@pytest.mark.parametrize("accepted", [False, True])
async def test_a_speed_challenge_of_a_deleted_book_is_not_told(
    app: App, *, kept_by_another: bool, accepted: bool
) -> None:
    book, found, on = await offered_speed(app)
    if accepted:
        _ = await app.answer(found.offer.id, "accepted", on)
    if kept_by_another:
        app.database.link(book, OTHER_READER)

    assert await app.books.delete(await app.account(), book) is None

    assert await app.of_day(on) is None
    assert await app.answer(found.offer.id, "accepted", on) is None
    for number in range(on + 1, on + 7):
        assert await app.of_day(number) is None
    assert stored(app) == 1
    assert await app.balance() == 0
    other = await app.add_book()
    _ = await app.read(other, on + 7, minutes=20)
    # The reading sessions of the deleted book are gone, so this one is the first.
    next_offer = await app.offered(drawn(on + 14))
    assert next_offer.offer.kind == "weekly_reading_time"


@pytest.mark.requirement("CHAL-014")
async def test_a_week_and_a_check_of_words_are_told_after_a_deleted_book(app: App) -> None:
    # Few enough minutes for a book that can still be deleted (BOOK-017).
    book = await a_week_of_reading(app, minutes=20)
    on = drawn(7)
    found = await app.offered(on)
    _ = await app.answer(found.offer.id, "accepted", on)

    assert await app.books.delete(await app.account(), book) is None
    week = await app.of_day(on)
    await app.set_goals("vocabulary")
    book = await app.add_book()
    _ = await app.read(book, on + 7, minutes=5, words=500, named=WORDS)
    words = await app.offered(drawn(on + 14, "earlier_words", KINDS_OF_WORDS))
    assert await app.books.delete(await app.account(), book) is None
    check = await app.offered(words.offer.offered_on.toordinal() - FIRST_DAY.toordinal())

    assert week is not None
    assert (week.offer, week.state) == (found.offer, "accepted")
    assert check.offer == words.offer


@pytest.mark.requirement("CHAL-009", "CHAL-014", "SCORE-005")
async def test_a_deleted_book_takes_the_points_of_its_speed_challenge(app: App) -> None:
    book, found, on = await offered_speed(app)
    _ = await app.answer(found.offer.id, "accepted", on)
    _ = await app.read(book, on + 1, minutes=5, words=575)
    assert await app.balance() > 30

    # Twenty minutes in four reading sessions can be deleted.
    assert await app.books.delete(await app.account(), book) is None

    assert await app.balance() == 0


async def parent_stored(app: App) -> None:
    async with app.database.begin() as work:
        parent = Account(id=PARENT, name=AccountName("Parent"), role="parent")
        assert await work.accounts.add(parent, PasswordHash("a hash"))


async def read_by_the_parent(app: App, *, own: bool) -> BookId:
    """Three reading sessions of the parent, in their own book or in one of a reader."""
    await parent_stored(app)
    await app.set_goals("reading_speed", account=PARENT)
    book = await app.add_book(PARENT if own else READER)
    if not own:
        app.database.link(book, PARENT)
    for number in range(3):
        _ = await app.read(book, number, minutes=5, words=500, reader=PARENT)
    return book


async def taken_from_the_parent(app: App, book: BookId) -> None:
    async with app.database.begin() as work:
        await work.books.unlink(book, PARENT)


@pytest.mark.requirement("CHAL-014")
async def test_no_speed_is_asked_in_the_book_of_another(app: App) -> None:
    book = await read_by_the_parent(app, own=False)
    await taken_from_the_parent(app, book)

    found = await app.offered(drawn(10, "reading_speed", KINDS_OF_SPEED, PARENT), PARENT)

    assert found.offer.kind == "weekly_reading_time"


@pytest.mark.requirement("CHAL-014")
@pytest.mark.parametrize("accepted", [False, True])
@pytest.mark.parametrize("own", [False, True])
async def test_a_speed_challenge_is_told_only_in_a_book_of_the_account(
    app: App, *, accepted: bool, own: bool
) -> None:
    book = await read_by_the_parent(app, own=own)
    on = drawn(10, "reading_speed", KINDS_OF_SPEED, PARENT)
    found = await app.offered(on, PARENT)
    assert found.offer.kind == "reading_speed"
    if accepted:
        _ = await app.answer(found.offer.id, "accepted", on, account=PARENT)
    if not own:
        await taken_from_the_parent(app, book)

    told = await app.of_day(on, PARENT)

    assert (told is not None) == own


@pytest.mark.requirement("CHAL-004")
async def test_a_parent_gets_the_challenges_of_its_goals_and_else_the_weekly_one(
    app: App,
) -> None:
    async with app.database.begin() as work:
        parent = Account(id=PARENT, name=AccountName("Parent"), role="parent")
        assert await work.accounts.add(parent, PasswordHash("a hash"))
    book = await app.add_book(PARENT)
    await app.set_goals("vocabulary", account=PARENT)
    _ = await app.read(book, 0, minutes=5, words=500, named=WORDS, reader=PARENT)
    both: tuple[ChallengeKind, ...] = ("weekly_reading_time", "earlier_words")
    on = drawn(10, "earlier_words", both, PARENT)

    found = await app.offered(on, PARENT)

    assert found.offer.kind == "earlier_words"
    await app.set_goals(account=PARENT)
    later = await app.offered(drawn(on + 7, reader=PARENT), PARENT)
    assert later.offer.kind == "weekly_reading_time"


KINDS_OF_WORDS: tuple[ChallengeKind, ...] = ("weekly_reading_time", "earlier_words")


async def offered_words(app: App) -> tuple[BookId, ChallengeView, int]:
    await app.set_goals("vocabulary")
    book = await app.add_book()
    _ = await app.read(book, 0, minutes=5, words=500, named=WORDS)
    on = drawn(10, "earlier_words", KINDS_OF_WORDS)
    return book, await app.offered(on), on


async def accepted_words(app: App) -> tuple[BookId, ChallengeView, int]:
    book, found, on = await offered_words(app)
    accepted = await app.answer(found.offer.id, "accepted", on)
    assert isinstance(accepted, ChallengeView)
    return book, accepted, on


async def answer_all(app: App, found: ChallengeView, on: int, *, wrong: int) -> ChallengeView:
    view = found
    for number, state in enumerate(found.questions):
        right = state.question.right
        option = (right + 1) % 3 if number < wrong else right
        answered = await app.answer_word(found.offer.id, state.question.id, option, on)
        assert isinstance(answered, ChallengeView)
        view = answered
    return view


@pytest.mark.requirement("CHAL-007", "CHAL-012")
async def test_the_questions_of_a_check_are_told_once_it_is_accepted(app: App) -> None:
    book, found, on = await offered_words(app)
    assert (found.offer.target, found.offer.usual, found.questions) == (4, None, ())
    (question_of_the_offer,) = app.database.state.challenge_questions[found.offer.id][:1]
    early = await app.answer_word(found.offer.id, question_of_the_offer.id, 0, on)
    assert early == Rejected("question_unknown")

    accepted = await app.answer(found.offer.id, "accepted", on)

    assert isinstance(accepted, ChallengeView)
    asked = [state.question.word for state in accepted.questions]
    words = [accepted.words[word] for word in asked if word is not None]
    assert [word.text for word in words] == list(WORDS)
    assert {word.book for word in words} == {book}
    assert all(word.explanation for word in words)


@pytest.mark.requirement("CHAL-007", "CHAL-009", "WORD-003")
@pytest.mark.parametrize(("wrong", "earned"), [(0, 15), (1, 15), (2, 0)])
async def test_four_right_answers_meet_a_check(app: App, wrong: int, earned: int) -> None:
    _, found, on = await accepted_words(app)
    before = await app.balance()

    checked = await answer_all(app, found, on, wrong=wrong)

    assert checked.progress == 5 - wrong
    assert checked.state == ("met" if earned else "accepted")
    assert await app.balance() - before == earned
    words = WordUseCases(app.database, ScriptedHardWordFinder(), app.clock)
    collection = await words.collection(READER)
    assert collection.learned == 5 - wrong


@pytest.mark.requirement("CHAL-007", "CHAL-009")
async def test_a_check_is_met_with_one_question_left_open(app: App) -> None:
    _, found, on = await accepted_words(app)

    for state in found.questions[:4]:
        _ = await app.answer_word(found.offer.id, state.question.id, state.question.right, on)

    told = await app.of_day(on)
    assert told is not None
    assert told.state == "met"


@pytest.mark.requirement("CHAL-002", "CHAL-012")
async def test_a_question_of_a_check_is_answered_once(app: App) -> None:
    _, found, on = await accepted_words(app)
    question = found.questions[0].question
    _ = await app.answer_word(found.offer.id, question.id, question.right, on)

    again = await app.answer_word(found.offer.id, question.id, question.right, on)
    other = await app.answer_word(found.offer.id, question.id, (question.right + 1) % 3, on)
    unknown = await app.answer_word(found.offer.id, QuestionId(UUID(int=9)), 0, on)

    assert isinstance(again, ChallengeView)
    assert again.progress == 1
    assert other == Rejected("question_answered")
    assert unknown == Rejected("question_unknown")


@pytest.mark.requirement("CHAL-008")
async def test_an_answer_of_a_check_counts_after_its_last_day(app: App) -> None:
    _, found, on = await accepted_words(app)

    checked = await answer_all(app, found, on + 9, wrong=0)

    assert checked.state == "met"


@pytest.mark.requirement("CHAL-009", "SCORE-005")
async def test_a_check_counts_without_a_reading_session_with_a_day(app: App) -> None:
    _, found, on = await accepted_words(app)
    _ = await answer_all(app, found, on, wrong=0)

    async with app.database.begin() as work:
        for session in await work.reading_sessions.handed_in(READER):
            await work.reading_sessions.discard(session.id)

    assert await app.balance() == 15
    told = await app.of_day(on)
    assert told is not None
    assert (len(told.questions), told.words) == (5, {})


async def book_statistics(app: App, book: BookId) -> dict[str, int]:
    """The book progress of the reader."""
    statistics = StatisticsUseCases(app.database)
    found = await statistics.book_progress(await app.account(), book)
    assert not isinstance(found, Rejected)
    return {each.key: each.value for each in found}


@pytest.mark.requirement("SES-016")
async def test_a_word_of_a_book_that_is_learned_in_a_check_counts(app: App) -> None:
    book, found, on = await accepted_words(app)
    assert "words_learned" not in await book_statistics(app, book)

    _ = await answer_all(app, found, on, wrong=0)

    assert (await book_statistics(app, book))["words_learned"] == 5


@pytest.mark.requirement("SES-016")
async def test_the_points_of_a_met_challenge_are_not_points_of_the_book(app: App) -> None:
    book, found, on = await offered_speed(app)
    _ = await app.answer(found.offer.id, "accepted", on)
    _ = await app.read(book, on + 1, minutes=5, words=575)
    met = await app.of_day(on + 1)
    assert met is not None
    assert met.state == "met"

    points = (await book_statistics(app, book))["points"]

    assert await app.balance() == points + 30


@pytest.mark.requirement("SES-016")
async def test_the_reading_and_the_words_of_another_reader_do_not_count(app: App) -> None:
    book = await app.add_book()
    app.database.link(book, OTHER_READER)
    await app.set_goals("vocabulary")
    await app.set_goals("vocabulary", account=OTHER_READER)
    _ = await app.read(book, 0, minutes=5, words=500, named=WORDS[:1])
    _ = await app.read(book, 0, minutes=5, words=500, named=WORDS, hour=11, reader=OTHER_READER)
    _ = await app.read(book, 2, minutes=5, words=500, named=[], reader=OTHER_READER)
    theirs = await StatisticsUseCases(app.database).book_progress(
        await app.account(OTHER_READER), book
    )
    assert not isinstance(theirs, Rejected)
    assert "words_learned" in {each.key for each in theirs}

    found = await book_statistics(app, book)

    assert (found["reading_sessions"], found["days_read"]) == (1, 1)
    assert "words_learned" not in found


@pytest.mark.requirement("WORD-003", "STAT-009")
async def test_a_word_learned_in_a_check_counts_from_the_next_reading_session(app: App) -> None:
    book, found, on = await accepted_words(app)
    _ = await answer_all(app, found, on, wrong=0)

    _ = await app.read(book, on + 1, minutes=5, words=500, named=[])

    statistics = await StatisticsUseCases(app.database).over_time(await app.account())
    learned = [each.value for each in statistics[-1].statistics if each.key == "words_learned"]
    assert learned == [5]
