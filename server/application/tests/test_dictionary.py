"""The lookup of unknown words in a dictionary, through the use cases on the fakes."""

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
from dogear_adapters.wiktionary import TIME_LIMIT
from dogear_application.assessment import (
    ATTEMPT_TIME_LIMIT,
    FIRST_RETRY_DELAY,
    Assessed,
    AssessmentUseCases,
    Postponed,
)
from dogear_application.books import BookUseCases
from dogear_application.kept import KeptUseCases, RetentionPeriod
from dogear_application.ports import (
    DictionaryEntry,
    LookedUp,
    RawAnswer,
    ReadPages,
)
from dogear_application.reading import GivenWords, ReadingUseCases
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
NOW = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)
START = NOW - timedelta(hours=1)
PHOTO = b"\xff\xd8\xff\xe0 a page"
PAGE = "The crow was pleased by the flattery of the fox. It dropped a morsel of cheese."
EN = Language("en")
MORSEL = DictionaryEntry("# A small piece of food.", ("https://example.org/morsel",))
QUONDAM = DictionaryEntry("# Former.", ())
SECOND = timedelta(seconds=1)
NINETY_DAYS = timedelta(days=90)


@dataclass(frozen=True, slots=True)
class App:
    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    database: MemoryDatabase
    clock: FixedClock
    dictionary: ScriptedDictionary

    @property
    def assessor(self) -> ScriptedAssessor:
        assessor = self.assessment.assessor
        assert isinstance(assessor, ScriptedAssessor)
        return assessor

    def kept(self, *, with_dictionary: bool = True) -> KeptUseCases:
        return KeptUseCases(
            database=self.database,
            clock=self.clock,
            retention=None,
            dictionary=self.dictionary if with_dictionary else None,
        )

    def stored(self) -> dict[str, DictionaryEntry | None]:
        return {word: entry for (_, _, word), (entry, _) in self.entries()}

    def entries(
        self,
    ) -> list[tuple[tuple[str, Language, str], tuple[DictionaryEntry | None, datetime]]]:
        return list(self.database.state.dictionary_entries.items())


@pytest.fixture
def app(
    books: BookUseCases,
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    database: MemoryDatabase,
    clock: FixedClock,
) -> App:
    dictionary = ScriptedDictionary({"morsel": MORSEL, "quondam": QUONDAM})
    return App(
        books,
        reading,
        replace(assessment, dictionary=dictionary),
        database,
        clock,
        dictionary,
    )


async def hand_in(
    app: App,
    words: Sequence[str],
    *,
    number: int = 1,
    reader: AccountId = READER,
    language: str = "en",
) -> ReadingSessionId:
    """A reading session with a photo of the page, handed in with these words."""
    session = ReadingSessionId(UUID(int=200 + number))
    book = await app.books.add(reader, "The Fox and the Crow", language, 48)
    assert isinstance(book, Book)
    _ = await app.reading.start(reader, session, book.id, START, goals=("vocabulary",))
    _ = await app.reading.stop(reader, session, START + timedelta(minutes=20))
    page = ReadPage(number=12, text=PAGE, framing="whole", legibility="clear")
    reader_of_pages = app.reading.page_reader
    assert isinstance(reader_of_pages, ScriptedPageReader)
    reader_of_pages.answer = ReadPages(pages=[page], model="a-model")
    scan = ScanId(UUID(int=300 + number))
    _ = await app.reading.scan(reader, session, scan, PHOTO, app.clock.now())
    named: GivenWords = [(word, "typed") for word in words]
    _ = await app.reading.complete_without_summary(
        reader, session, START + timedelta(minutes=25), named
    )
    assert await app.reading.pages_complete(reader, session, "en") is None
    return session


async def assessed(app: App, words: Sequence[str], *, number: int = 1) -> None:
    session = await hand_in(app, words, number=number)
    assert await app.assessment.assess_next() == Assessed(session)


@pytest.mark.requirement("WORD-018")
async def test_what_the_dictionary_says_goes_to_the_model_by_the_word_as_it_is_asked(
    app: App,
) -> None:
    await assessed(app, ["Morsel", "flattery", "quondam"])

    request = app.assessor.assessed[-1]
    assert request.words == ("Morsel", "flattery")
    assert request.general_words == ("quondam",)
    assert request.dictionary == (("Morsel", MORSEL.text), ("quondam", QUONDAM.text))
    assert app.dictionary.asked == [(EN, ("morsel", "flattery", "quondam"))]


@pytest.mark.requirement("WORD-018")
async def test_a_near_match_is_looked_up_as_the_book_prints_it(app: App) -> None:
    await assessed(app, ["morsels"])

    assert app.dictionary.asked == [(EN, ("morsel",))]
    assert app.assessor.assessed[-1].dictionary == (("morsel", MORSEL.text),)


@pytest.mark.requirement("WORD-018", "PRIV-010")
async def test_a_term_of_five_words_is_not_looked_up_and_is_still_explained(app: App) -> None:
    term = "one two three four five"

    await assessed(app, [term, "r2d2", "morsel"])

    request = app.assessor.assessed[-1]
    assert request.general_words == (term, "r2d2")
    assert app.dictionary.asked == [(EN, ("morsel",))]
    async with app.database.begin() as work:
        words = await work.unknown_words.of_reader(READER)
        explanations = await work.unknown_words.explanations([word.id for word in words])
    assert len(explanations) == 3


@pytest.mark.requirement("WORD-018")
async def test_without_a_dictionary_nothing_is_asked_and_nothing_stored(app: App) -> None:
    without = replace(app, assessment=replace(app.assessment, dictionary=None))

    await assessed(without, ["morsel"])

    assert without.assessor.assessed[-1].dictionary == ()
    assert app.dictionary.asked == []
    assert app.entries() == []


@pytest.mark.requirement("WORD-018")
@pytest.mark.parametrize("words", [[], ["one two three four five"]], ids=["none", "none to send"])
async def test_without_a_word_to_look_up_the_dictionary_is_not_asked(
    app: App, words: list[str]
) -> None:
    await assessed(app, words)

    assert app.dictionary.asked == []
    assert app.entries() == []


@pytest.mark.requirement("WORD-018")
async def test_a_book_in_a_language_that_the_dictionary_lacks_is_not_looked_up(app: App) -> None:
    session = await hand_in(app, ["morsel"], language="fr")

    assert await app.assessment.assess_next() == Assessed(session)

    assert app.dictionary.asked == []
    assert app.entries() == []


@pytest.mark.requirement("WORD-019")
async def test_an_outage_costs_no_explanation_and_stores_nothing(app: App) -> None:
    app.dictionary.rejected = Rejected("dictionary_unavailable")

    await assessed(app, ["morsel"])

    assert app.assessor.assessed[-1].dictionary == ()
    assert len(app.database.state.explanations) == 1
    assert len(app.dictionary.asked) == 1
    assert app.entries() == []


@pytest.mark.requirement("WORD-019")
async def test_the_next_attempt_asks_the_dictionary_again(app: App) -> None:
    session = await hand_in(app, ["morsel"])
    app.dictionary.rejected = Rejected("dictionary_unavailable")
    app.assessor.answers = [Rejected("assessor_unavailable")]
    assert await app.assessment.assess_next() == Postponed(session, "assessor_unavailable", 1)

    app.clock.moment = app.clock.now() + timedelta(days=1)
    assert await app.assessment.assess_next() == Assessed(session)

    assert len(app.dictionary.asked) == 2


@pytest.mark.requirement("WORD-019")
async def test_stored_answers_still_count_during_an_outage(app: App) -> None:
    await assessed(app, ["morsel"])
    app.dictionary.rejected = Rejected("dictionary_unavailable")

    await assessed(app, ["morsel", "flattery"], number=2)

    assert app.dictionary.asked[-1] == (EN, ("flattery",))
    assert app.assessor.assessed[-1].dictionary == (("morsel", MORSEL.text),)


@pytest.mark.requirement("WORD-019")
async def test_no_unit_of_work_is_open_while_the_dictionary_is_asked(app: App) -> None:
    seen: list[int] = []

    async def look() -> None:
        seen.append(app.database.open_units)

    app.dictionary.observe = look

    await assessed(app, ["morsel"])

    assert seen == [0]


@pytest.mark.requirement("WORD-019")
def test_the_dictionary_and_the_worker_are_done_before_the_next_attempt_is_due() -> None:
    assert ATTEMPT_TIME_LIMIT + TIME_LIMIT < FIRST_RETRY_DELAY


@pytest.mark.requirement("WORD-020")
async def test_a_word_that_one_reader_looked_up_is_not_asked_for_another(app: App) -> None:
    await assessed(app, ["Morsel", "flattery"])
    session = await hand_in(app, ["morsel", "flattery", "cheese"], number=2, reader=OTHER_READER)

    assert await app.assessment.assess_next() == Assessed(session)

    assert app.dictionary.asked[-1] == (EN, ("cheese",))
    assert app.assessor.assessed[-1].dictionary == (("morsel", MORSEL.text),)
    # A word that the dictionary does not hold is stored too.
    assert app.stored() == {"morsel": MORSEL, "flattery": None, "cheese": None}


@pytest.mark.requirement("WORD-020")
@pytest.mark.parametrize(
    ("later", "asked"),
    [(NINETY_DAYS - SECOND, 1), (NINETY_DAYS, 2)],
    ids=["a second younger", "90 days"],
)
async def test_an_answer_is_taken_while_it_is_less_than_90_days_old(
    app: App, later: timedelta, asked: int
) -> None:
    await assessed(app, ["morsel"])
    app.clock.moment = NOW + later

    await assessed(app, ["morsel"], number=2)

    assert len(app.dictionary.asked) == asked
    assert [at for _, (_, at) in app.entries()] == [NOW if asked == 1 else NOW + later]


@pytest.mark.requirement("WORD-020")
async def test_a_dictionary_of_another_name_is_asked_again(app: App) -> None:
    await assessed(app, ["morsel"])
    app.dictionary.version = "scripted-2"

    await assessed(app, ["morsel"], number=2)

    assert len(app.dictionary.asked) == 2


@pytest.mark.requirement("PRIV-011")
@pytest.mark.parametrize("name", ["scripted-1", "another-1"])
async def test_an_answer_goes_when_it_is_90_days_old(app: App, name: str) -> None:
    async with app.database.begin() as work:
        await work.dictionary_entries.store(name, EN, {"old": MORSEL}, NOW - NINETY_DAYS)
        await work.dictionary_entries.store(name, EN, {"new": None}, NOW - NINETY_DAYS + SECOND)

    _ = await app.kept().forget()

    assert app.stored() == {"new": None}


@pytest.mark.requirement("PRIV-011")
async def test_without_a_dictionary_every_answer_goes(app: App) -> None:
    await assessed(app, ["morsel"])

    _ = await app.kept(with_dictionary=False).forget()

    assert app.entries() == []


@pytest.mark.requirement("PRIV-011")
async def test_a_word_that_went_is_asked_again(app: App) -> None:
    await assessed(app, ["morsel"])
    _ = await app.kept(with_dictionary=False).forget()

    await assessed(app, ["morsel"], number=2)

    assert len(app.dictionary.asked) == 2


@pytest.mark.requirement("PRIV-006", "PRIV-011")
async def test_what_a_kept_answer_was_told_stays_when_the_looked_up_word_goes(app: App) -> None:
    models = ScriptedRawAnswerModels(
        assessment_answers=[RawAnswer("an answer", "end_turn", "a-model", "a-version")]
    )
    kept_app = replace(app, assessment=replace(app.assessment, raw_models=models))
    await assessed_raw(kept_app, ["morsel"])
    async with app.database.begin() as work:
        await work.dictionary_entries.forget_all()
    week = replace(app.kept(), retention=RetentionPeriod(7))

    _ = await week.forget()

    (answer,) = app.database.state.raw_answers.values()
    assert answer.told is not None
    assert answer.told.dictionary == (LookedUp("morsel", MORSEL),)


async def assessed_raw(app: App, words: Sequence[str]) -> None:
    session = await hand_in(app, words)
    assert await app.assessment.assess_next() == Assessed(session)
