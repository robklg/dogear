"""What an instance with a retention period keeps of photos and raw answers, and when it goes."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedAssessor,
    ScriptedDictionary,
    ScriptedPageReader,
    ScriptedRawAnswerModels,
)
from dogear_application.assessment import AssessmentUseCases, Stale
from dogear_application.books import BookUseCases
from dogear_application.kept import KeptUseCases, RetentionPeriod, Wanted
from dogear_application.ports import (
    DictionaryEntry,
    Judgement,
    KeptAnswer,
    KeptOfSession,
    RawAnswer,
    ReadPages,
    ToldToModel,
)
from dogear_application.reading import GivenWords, ReadingUseCases, Retake
from dogear_domain.accounts import Account, AccountName, BirthDate
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import ReadPage, Scan
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
PARENT = Account(id=AccountId(UUID(int=103)), name=AccountName("Parent"), role="parent")
SESSION = ReadingSessionId(UUID(int=201))
OTHER_SESSION = ReadingSessionId(UUID(int=202))
SCAN = ScanId(UUID(int=301))
SECOND_SCAN = ScanId(UUID(int=302))
NOW = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)
START = NOW - timedelta(hours=1)
STOP = NOW - timedelta(minutes=30)
PHOTO = b"\xff\xd8\xff\xe0 a page"
OTHER_PHOTO = b"\xff\xd8\xff\xe0 another page"
TEXT = "The fox sat by the river and waited for the crow."
DUTCH = Language("nl")
WEEK = RetentionPeriod(7)
SECOND = timedelta(seconds=1)

READ = ReadPages(
    pages=[ReadPage(number=12, text=TEXT, framing="whole", legibility="clear")], model="a-model"
)
NOTHING = ReadPages(pages=[], model="a-model")


def raw(text: str, model: str = "a-model") -> RawAnswer:
    return RawAnswer(text=text, stop_reason="end_turn", model=model, instructions="a-version")


@dataclass(frozen=True, slots=True)
class App:
    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    database: MemoryDatabase
    clock: FixedClock
    models: ScriptedRawAnswerModels

    def kept(self, retention: RetentionPeriod | None = WEEK) -> KeptUseCases:
        return KeptUseCases(database=self.database, clock=self.clock, retention=retention)

    async def of(self, session: ReadingSessionId = SESSION) -> KeptOfSession:
        async with self.database.begin() as work:
            return await work.kept.of_session(session)

    async def photos(self, session: ReadingSessionId = SESSION) -> list[ScanId]:
        return [photo.scan for photo in (await self.of(session)).photos]

    async def answers(self, session: ReadingSessionId = SESSION) -> list[KeptAnswer]:
        return list((await self.of(session)).answers)

    async def texts(self, session: ReadingSessionId = SESSION) -> list[str]:
        return [answer.raw.text for answer in await self.answers(session)]

    async def scan(
        self, scan: ScanId | Retake = SCAN, photo: bytes = PHOTO
    ) -> Scan | Rejected[str]:
        return await self.reading.scan(READER, SESSION, scan, photo, self.clock.now())


@pytest.fixture
def models() -> ScriptedRawAnswerModels:
    return ScriptedRawAnswerModels(
        pages=READ,
        page_answers=[raw("the pages")],
        underlines=(),
        underline_answers=[raw("the underlines")],
    )


@pytest.fixture
def app(
    books: BookUseCases,
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    clock: FixedClock,
    models: ScriptedRawAnswerModels,
) -> App:
    database = reading.database
    assert isinstance(database, MemoryDatabase)
    return App(
        books,
        replace(reading, raw_models=models),
        replace(assessment, raw_models=models),
        database,
        clock,
        models,
    )


async def add_book(app: App, reader: AccountId = READER) -> BookId:
    book = await app.books.add(reader, "De vos en de raaf", "nl", 48)
    assert isinstance(book, Book)
    return book.id


async def stop_session(
    app: App,
    session: ReadingSessionId = SESSION,
    reader: AccountId = READER,
    goals: Sequence[Skill] = (),
) -> BookId:
    book = await add_book(app, reader)
    _ = await app.reading.start(reader, session, book, START, goals)
    _ = await app.reading.stop(reader, session, STOP)
    return book


@pytest.fixture
async def stopped(app: App) -> BookId:
    return await stop_session(app, goals=("vocabulary",))


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_the_photo_is_kept_while_the_page_reader_is_asked(app: App) -> None:
    seen: list[list[ScanId]] = []

    async def look() -> None:
        assert app.database.open_units == 0
        seen.append(await app.photos())

    app.models.observe = look

    _ = await app.scan()

    assert seen[0] == [SCAN]
    async with app.database.begin() as work:
        kept = await work.kept.photo(SCAN)
    assert kept is not None
    assert (kept.photo.content, kept.kept_at) == (PHOTO, NOW)


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_the_raw_answers_of_both_finders_are_kept_after_a_success(app: App) -> None:
    scanned = await app.scan()

    assert isinstance(scanned, Scan)
    assert await app.photos() == [SCAN]
    assert [
        (each.kind, each.scan, each.raw.text, each.kept_at, each.told)
        for each in await app.answers()
    ] == [
        ("page_reading", SCAN, "the pages", NOW, None),
        ("underlines", SCAN, "the underlines", NOW, None),
    ]


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_the_photo_and_the_raw_answers_stay_where_no_page_is_found(app: App) -> None:
    app.models.pages = NOTHING

    assert await app.scan() == Rejected("page_not_recognised")

    assert await app.photos() == [SCAN]
    assert "the pages" in await app.texts()


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_got_no_answer_is_kept_once_and_its_answers_follow_each_other(
    app: App,
) -> None:
    app.models.pages = Rejected("page_reading_unavailable")
    app.models.page_answers = []
    app.models.underline_answers = []
    assert await app.scan() == Rejected("page_reading_unavailable")
    assert (await app.photos(), await app.answers()) == ([SCAN], [])

    app.models.page_answers = [raw("first"), raw("second")]
    app.clock.advance(SECOND)
    assert await app.scan() == Rejected("page_reading_unavailable")
    app.models.pages = READ
    app.models.page_answers = [raw("third")]
    app.clock.advance(SECOND)
    _ = await app.scan()

    assert await app.photos() == [SCAN]
    assert await app.texts() == ["first", "second", "third"]
    assert [photo.kept_at for photo in (await app.of()).photos] == [NOW]


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_a_repeat_of_a_recorded_photo_is_not_kept(app: App) -> None:
    _ = await app.scan()
    _ = await app.kept(None).forget()

    _ = await app.scan()

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-006")
@pytest.mark.parametrize(
    "content", [b"no picture", PHOTO * 400_000], ids=["malformed", "too large"]
)
@pytest.mark.usefixtures("stopped")
async def test_a_photo_outside_its_bounds_is_not_kept(app: App, content: bytes) -> None:
    assert isinstance(await app.scan(photo=content), Rejected)

    assert await app.photos() == []


@pytest.mark.requirement("PRIV-006")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_past_the_bound_of_a_reading_session_is_not_kept(app: App) -> None:
    app.models.pages = READ
    for number in range(60):
        _ = await app.scan(ScanId(UUID(int=1000 + number)))

    assert await app.scan() == Rejected("scans_too_many")

    assert SCAN not in await app.photos()


@pytest.mark.requirement("PRIV-006")
async def test_without_a_retention_period_nothing_is_kept_and_the_answers_are_the_same(
    app: App, page_reader: ScriptedPageReader
) -> None:
    _ = await stop_session(app)
    page_reader.answer = READ
    without = replace(app.reading, raw_models=None)
    with_kept = await app.scan()
    _ = await app.reading.discard(READER, SESSION)
    _ = await stop_session(app, OTHER_SESSION)

    scanned = await without.scan(READER, OTHER_SESSION, SECOND_SCAN, PHOTO, NOW)

    assert isinstance(with_kept, Scan)
    assert isinstance(scanned, Scan)
    assert replace(scanned, id=SCAN, session=SESSION) == with_kept
    assert (await app.photos(OTHER_SESSION), await app.answers(OTHER_SESSION)) == ([], [])


@pytest.mark.requirement("PRIV-007")
@pytest.mark.usefixtures("stopped")
async def test_a_kept_photo_goes_at_the_end_of_the_retention_period(app: App) -> None:
    _ = await app.scan()
    app.clock.advance(timedelta(days=7) - SECOND)

    forgotten = await app.kept().forget()

    assert (forgotten.photos, forgotten.answers, await app.photos()) == (0, 0, [SCAN])
    # A later answer about this photo, within its period.
    async with app.database.begin() as work:
        await work.kept.add_answers(
            [KeptAnswer(UUID(int=900), SESSION, SCAN, "page_reading", raw("late"), app.clock.now())]
        )
    app.clock.advance(SECOND)

    forgotten = await app.kept().forget()

    assert (forgotten.photos, forgotten.answers) == (1, 3)
    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-007")
async def test_a_raw_answer_about_an_assessment_goes_by_its_own_moment(app: App) -> None:
    await hand_in(app)
    _ = await app.scan()
    app.clock.advance(timedelta(days=1))
    app.models.assessment_answers = [raw("the assessment")]
    _ = await app.assessment.assess_next()
    app.clock.advance(timedelta(days=6))

    _ = await app.kept().forget()

    assert (await app.photos(), await app.texts()) == ([], ["the assessment"])
    app.clock.advance(timedelta(days=1))
    _ = await app.kept().forget()
    assert await app.answers() == []
    assert SESSION in app.database.state.assessments
    assert SESSION in app.database.state.sessions
    assert app.database.state.scans[SCAN].pages


@pytest.mark.requirement("PRIV-007")
@pytest.mark.usefixtures("stopped")
async def test_without_a_retention_period_all_that_was_kept_goes(app: App) -> None:
    _ = await app.scan()

    forgotten = await app.kept(None).forget()

    assert (forgotten.photos, forgotten.answers) == (1, 2)
    assert (await app.photos(), await app.answers()) == ([], [])
    assert app.database.state.scans[SCAN].pages


async def hand_in(app: App, goals: Sequence[Skill] = (), words: Sequence[str] = ()) -> None:
    _ = await stop_session(app, goals=goals)
    named: GivenWords = [(word, "typed") for word in words]
    _ = await app.reading.submit_summary(READER, SESSION, "A fox waits.", NOW, named or None)
    _ = await app.reading.pages_complete(READER, SESSION, "nl")


@pytest.mark.requirement("KEPT-002", "WORD-013")
@pytest.mark.parametrize("word", ["riverr", "River!"], ids=["as typed", "as printed"])
async def test_a_reading_session_is_found_by_either_spelling_of_a_word(app: App, word: str) -> None:
    _ = await stop_session(app, goals=("vocabulary",))
    _ = await app.scan()
    words: GivenWords = [("riverr", "typed")]
    _ = await app.reading.submit_summary(READER, SESSION, "A fox waits.", NOW, words)
    _ = await app.reading.pages_complete(READER, SESSION, "nl")
    _ = await app.assessment.assess_next()

    found = await app.kept().find(Wanted(word=word))

    assert [each.session.id for each in found] == [SESSION]


@pytest.mark.requirement("PRIV-008")
async def test_a_removed_photo_goes_with_its_answers_and_those_about_the_assessment(
    app: App,
) -> None:
    await hand_in(app)
    _ = await app.scan()
    app.models.page_answers = [raw("the other pages")]
    app.models.underline_answers = []
    _ = await app.scan(SECOND_SCAN, OTHER_PHOTO)
    app.models.assessment_answers = [raw("the assessment")]
    _ = await app.assessment.assess_next()

    _ = await app.reading.remove_scan(READER, SESSION, SCAN)

    assert await app.photos() == [SECOND_SCAN]
    assert await app.texts() == ["the other pages"]


@pytest.mark.requirement("PRIV-008")
@pytest.mark.usefixtures("stopped")
async def test_a_removed_photo_that_gave_no_page_goes(app: App) -> None:
    app.models.pages = NOTHING
    _ = await app.scan()

    _ = await app.reading.remove_scan(READER, SESSION, SCAN)

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-008")
@pytest.mark.parametrize("pages", [READ, NOTHING], ids=["read", "refused"])
@pytest.mark.parametrize("earlier", [0, 60], ids=["within the bound", "past the bound"])
@pytest.mark.usefixtures("stopped")
async def test_an_answer_that_comes_after_the_removal_of_its_photo_is_not_kept(
    app: App, pages: ReadPages, earlier: int
) -> None:
    app.models.pages = pages

    async def remove() -> None:
        app.models.observe = None
        # Removals of other photos, so that the session holds as many photos as it may.
        for number in range(earlier):
            _ = await app.reading.remove_scan(READER, SESSION, ScanId(UUID(int=1000 + number)))
        _ = await app.reading.remove_scan(READER, SESSION, SCAN)

    app.models.observe = remove

    _ = await app.scan()

    assert SCAN not in await app.photos()
    assert all(answer.scan != SCAN for answer in await app.answers())


@pytest.mark.requirement("PRIV-008")
@pytest.mark.usefixtures("stopped")
async def test_a_removal_that_comes_before_its_photo_keeps_nothing_of_it(app: App) -> None:
    _ = await app.reading.remove_scan(READER, SESSION, SCAN)

    _ = await app.scan()

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-008")
async def test_a_removal_of_a_photo_of_another_session_or_account_deletes_nothing(
    app: App,
) -> None:
    await hand_in(app)
    _ = await app.scan()
    app.models.assessment_answers = [raw("the assessment")]
    _ = await app.assessment.assess_next()
    _ = await stop_session(app, OTHER_SESSION)

    assert await app.reading.remove_scan(READER, OTHER_SESSION, SCAN) == Rejected("scan_conflict")
    assert await app.reading.remove_scan(OTHER_READER, SESSION, SCAN) == Rejected(
        "reading_session_unknown"
    )

    assert await app.photos() == [SCAN]
    assert "the assessment" in await app.texts()


@pytest.mark.requirement("PRIV-008")
@pytest.mark.usefixtures("stopped")
async def test_a_discarded_reading_session_keeps_nothing(app: App) -> None:
    _ = await app.scan()

    assert await app.reading.discard(READER, SESSION) is None

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-008")
@pytest.mark.usefixtures("stopped")
async def test_a_reading_session_that_is_discarded_while_its_photo_is_read_keeps_nothing(
    app: App,
) -> None:
    async def discard() -> None:
        app.models.observe = None
        _ = await app.reading.discard(READER, SESSION)

    app.models.observe = discard

    assert await app.scan() == Rejected("reading_session_unknown")

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-008")
@pytest.mark.parametrize("who", ["reader", "parent"])
async def test_a_deleted_book_keeps_nothing(app: App, who: str) -> None:
    book = await stop_session(app)
    _ = await app.scan()
    async with app.database.begin() as work:
        account = await work.accounts.account(READER)
    assert account is not None

    assert await app.books.delete(PARENT if who == "parent" else account, book) is None

    assert (await app.photos(), await app.answers()) == ([], [])


@pytest.mark.requirement("PRIV-008")
@pytest.mark.usefixtures("stopped")
async def test_a_photo_that_is_taken_again_stays(app: App) -> None:
    _ = await app.scan()

    _ = await app.scan(Retake(SECOND_SCAN, of=SCAN), OTHER_PHOTO)

    assert await app.photos() == [SCAN, SECOND_SCAN]


@pytest.mark.requirement("PRIV-006")
async def test_each_attempt_of_an_assessment_is_kept_with_what_the_model_was_told(
    app: App,
) -> None:
    await hand_in(app)
    _ = await app.scan()
    await set_age(app, born=2017)
    app.models.assessment = Judgement((), (), model="a-model", rubric="a-rubric")
    app.models.assessment_answers = [raw("unusable")]
    _ = await app.assessment.assess_next()
    app.models.assessment = Rejected("assessor_unavailable")
    app.models.assessment_answers = [raw("broken"), raw("broken again")]
    app.clock.advance(timedelta(hours=1))
    _ = await app.assessment.assess_next()
    app.models.assessment = None
    app.models.assessment_answers = [raw("usable")]
    app.clock.advance(timedelta(hours=1))
    _ = await app.assessment.assess_next()

    await set_age(app, born=2011)

    kept = [answer for answer in await app.answers() if answer.kind == "assessment"]
    assert [answer.raw.text for answer in kept] == [
        "unusable",
        "broken",
        "broken again",
        "usable",
    ]
    asked = app.models.assessed[0]
    assert {answer.told for answer in kept} == {ToldToModel(DUTCH, asked.youngest, asked.oldest)}
    assert {answer.scan for answer in kept} == {None}


@pytest.mark.requirement("PRIV-006")
async def test_a_kept_answer_names_what_was_looked_up_for_its_attempt(app: App) -> None:
    await hand_in(app, goals=("vocabulary",), words=("fox", "quondam", "river"))
    _ = await app.scan()
    entry = DictionaryEntry("# An animal.", ())
    dictionary = ScriptedDictionary({"fox": entry})
    informed = replace(app.assessment, dictionary=dictionary)
    app.models.assessment = Rejected("assessor_unavailable")
    app.models.assessment_answers = [raw("the first")]
    dictionary.rejected = Rejected("dictionary_unavailable")
    _ = await informed.assess_next()
    dictionary.rejected = None
    app.models.assessment = None
    app.models.assessment_answers = [raw("the second")]
    app.clock.advance(timedelta(hours=1))
    _ = await informed.assess_next()

    told = [each.told for each in await app.answers() if each.kind == "assessment"]

    looked_up = [
        {each.word: each.entry for each in one.dictionary or ()} for one in told if one is not None
    ]
    # No word got an answer in the first attempt.
    assert looked_up == [{}, {"fox": entry, "quondam": None, "river": None}]


@pytest.mark.requirement("PRIV-006")
async def test_a_kept_answer_without_a_dictionary_names_no_lookup(app: App) -> None:
    await hand_in(app, goals=("vocabulary",), words=("quondam",))
    _ = await app.scan()
    app.models.assessment_answers = [raw("the assessment")]

    _ = await app.assessment.assess_next()

    (told,) = [each.told for each in await app.answers() if each.kind == "assessment"]
    assert told is not None
    assert told.dictionary is None


async def set_age(app: App, born: int) -> None:
    async with app.database.begin() as work:
        await work.accounts.set_tier(
            READER, BirthDate(datetime(born, 1, 1, tzinfo=UTC).date()), None
        )


@pytest.mark.requirement("PRIV-006")
async def test_pages_that_changed_during_an_assessment_keep_none_of_its_answers(
    app: App,
) -> None:
    await hand_in(app)
    _ = await app.scan()
    app.models.assessment_answers = [raw("the assessment")]

    async def add_a_page() -> None:
        app.models.observe = None
        app.models.pages = ReadPages(
            pages=[ReadPage(number=13, text="More.", framing="whole", legibility="clear")],
            model="a-model",
        )
        _ = await app.scan(SECOND_SCAN, OTHER_PHOTO)

    app.models.observe = add_a_page

    assert await app.assessment.assess_next() == Stale(SESSION)

    assert "the assessment" not in await app.texts()


@pytest.mark.requirement("PRIV-006")
async def test_the_assessment_is_the_same_with_and_without_a_retention_period(
    app: App, assessor: ScriptedAssessor
) -> None:
    await hand_in(app)
    _ = await app.scan()
    before = app.database.state.copy()
    _ = await app.assessment.assess_next()
    with_kept = app.database.state.assessments[SESSION]
    app.database.state = before

    _ = await replace(app.assessment, raw_models=None).assess_next()

    without = app.database.state.assessments[SESSION]
    assert app.models.assessed == assessor.assessed
    assert [question.text for question in without.questions] == [
        question.text for question in with_kept.questions
    ]
