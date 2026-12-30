"""Unknown words through the use cases, on the fakes."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedAssessor,
    ScriptedHardWordFinder,
    ScriptedPageReader,
    ScriptedRawAnswerModels,
    ScriptedUnderlineFinder,
)
from dogear_application.assessment import (
    Assessed,
    AssessmentUseCases,
    Dropped,
    Postponed,
    Stale,
)
from dogear_application.books import BookUseCases
from dogear_application.ports import Judgement, PageReader, PageReaderRejection, ReadPages
from dogear_application.reading import (
    FIND_UNDERLINES,
    GivenWords,
    ReadingSessionView,
    ReadingUseCases,
)
from dogear_application.statistics import StatisticsUseCases
from dogear_application.words import CollectionPage, Suggestions, WordUseCases
from dogear_derived.score import Part
from dogear_derived.statistics import Statistic
from dogear_domain.accounts import Account, AccountName
from dogear_domain.assessment import Question, QuestionDraft, WordDraft
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill
from dogear_domain.words import Way

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
# The clock of the tests is at 17:00.
START = datetime.fromisoformat("2026-03-14T16:00:00+00:00")
PHOTO = b"\xff\xd8\xff\xe0 a page"
SENTENCE = "The crow was pleased by the flattery of the fox."
PAGE = f"{SENTENCE} It dropped a morsel of cheese."
OTHER_PAGE = "An owl woke before the others and counted the stars."
VOCABULARY: tuple[Skill, ...] = ("vocabulary",)


@dataclass(frozen=True, slots=True)
class App:
    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    words: WordUseCases
    statistics: StatisticsUseCases
    database: MemoryDatabase

    @property
    def clock(self) -> FixedClock:
        clock = self.reading.clock
        assert isinstance(clock, FixedClock)
        return clock

    @property
    def assessor(self) -> ScriptedAssessor:
        assessor = self.assessment.assessor
        assert isinstance(assessor, ScriptedAssessor)
        return assessor

    @property
    def finder(self) -> ScriptedHardWordFinder:
        finder = self.words.finder
        assert isinstance(finder, ScriptedHardWordFinder)
        return finder

    @property
    def underline_finder(self) -> ScriptedUnderlineFinder:
        finder = self.reading.underline_finder
        assert isinstance(finder, ScriptedUnderlineFinder)
        return finder

    @property
    def page_reader(self) -> ScriptedPageReader:
        reader = self.reading.page_reader
        assert isinstance(reader, ScriptedPageReader)
        return reader


@pytest.fixture
def app(
    books: BookUseCases,
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    words: WordUseCases,
    database: MemoryDatabase,
) -> App:
    return App(books, reading, assessment, words, StatisticsUseCases(database), database)


def session_of(day: int) -> ReadingSessionId:
    return ReadingSessionId(UUID(int=300 + day))


async def add_book(app: App, language: str = "en") -> BookId:
    book = await app.books.add(READER, "The Fox and the Crow", language, 48)
    assert isinstance(book, Book)
    return book.id


def reads(app: App, text: str) -> None:
    page = ReadPage(number=12, text=text, framing="whole", legibility="clear")
    app.page_reader.answer = ReadPages(pages=[page], model="a-model")


async def stopped(
    app: App,
    day: int,
    *,
    book: BookId | None = None,
    goals: tuple[Skill, ...] = VOCABULARY,
) -> ReadingSessionId:
    session = session_of(day)
    start = START + timedelta(days=day)
    app.clock.moment = start + timedelta(hours=1)
    book = book or await add_book(app)
    _ = await app.reading.start(READER, session, book, start, goals=goals)
    _ = await app.reading.stop(READER, session, start + timedelta(minutes=20))
    return session


async def photograph(app: App, session: ReadingSessionId, text: str, number: int = 1) -> None:
    reads(app, text)
    scan = ScanId(UUID(int=session.int * 1000 + number))
    stored = await app.reading.scan(READER, session, scan, PHOTO, app.clock.now())
    assert not isinstance(stored, Rejected)


async def hand_in(
    app: App,
    session: ReadingSessionId,
    words: Sequence[str] | None,
    *,
    summary: str | None = None,
    way: Way = "typed",
) -> ReadingSessionView:
    at = START + timedelta(days=session.int - 300, minutes=25)
    named: GivenWords | None = None if words is None else [(word, way) for word in words]
    if summary is None:
        view = await app.reading.complete_without_summary(READER, session, at, named)
    else:
        view = await app.reading.submit_summary(READER, session, summary, at, named)
    assert isinstance(view, ReadingSessionView)
    return view


async def assess(app: App, session: ReadingSessionId) -> object:
    assert await app.reading.pages_complete(READER, session, "en") is None
    return await app.assessment.assess_next()


async def read(
    app: App,
    day: int,
    words: Sequence[str] | None,
    *,
    text: str | None = PAGE,
    goals: tuple[Skill, ...] = VOCABULARY,
) -> ReadingSessionId:
    """A reading session with a photo, handed in with these words and assessed."""
    session = await stopped(app, day, goals=goals)
    if text is not None:
        await photograph(app, session, text)
    _ = await hand_in(app, session, words)
    _ = await assess(app, session)
    return session


async def read_in(app: App, book: BookId, day: int, words: Sequence[str]) -> ReadingSessionId:
    """As `read`, in this book."""
    session = await stopped(app, day, book=book)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, words)
    _ = await assess(app, session)
    return session


async def view_of(app: App, session: ReadingSessionId) -> ReadingSessionView:
    view = await app.reading.get(READER, session)
    assert isinstance(view, ReadingSessionView)
    return view


async def word_questions(app: App, session: ReadingSessionId) -> Sequence[Question]:
    view = await view_of(app, session)
    assert view.quiz is not None
    return [each.question for each in view.quiz.questions if each.question.kind == "word"]


async def answer(app: App, session: ReadingSessionId, *, right: bool = True) -> None:
    for question in await word_questions(app, session):
        option = question.right if right else (question.right + 1) % 3
        answered = await app.reading.answer(READER, session, question.id, option)
        assert not isinstance(answered, Rejected)


def recorded(app: App, session: ReadingSessionId) -> Sequence[str] | None:
    named = app.database.state.named.get(session)
    return None if named is None else [word.text for word in named.words]


async def collected(app: App, reader: AccountId = READER, page: int = 1) -> CollectionPage:
    return await app.words.collection(reader, page)


@pytest.mark.requirement("WORD-001")
@pytest.mark.parametrize("summary", ["A fox flatters a crow.", None])
@pytest.mark.parametrize(("words", "kept"), [([], []), (["flattery"], ["flattery"]), (None, None)])
async def test_each_hand_in_records_that_the_reader_looked_for_words(
    app: App, summary: str | None, words: list[str] | None, kept: list[str] | None
) -> None:
    session = await stopped(app, 0)

    _ = await hand_in(app, session, words, summary=summary)

    assert recorded(app, session) == kept


@pytest.mark.requirement("WORD-001")
async def test_a_reading_session_without_the_goal_records_no_words(app: App) -> None:
    session = await stopped(app, 0, goals=("comprehension",))

    _ = await hand_in(app, session, ["flattery"])

    assert recorded(app, session) is None


@pytest.mark.requirement("WORD-001", "SES-003")
@pytest.mark.parametrize("summary", ["A fox flatters a crow.", None])
async def test_a_repeated_hand_in_keeps_the_words_of_the_first(
    app: App, summary: str | None
) -> None:
    session = await stopped(app, 0)
    _ = await hand_in(app, session, ["flattery"], summary=summary)

    _ = await hand_in(app, session, ["morsel"], summary=summary)

    assert recorded(app, session) == ["flattery"]


@pytest.mark.requirement("WORD-002")
async def test_a_hand_in_is_not_refused_for_its_words(app: App) -> None:
    session = await stopped(app, 0)

    view = await hand_in(app, session, ["", "42", "a" * 61, "Morsel", "morsel!"])

    assert view.quiz is not None
    assert recorded(app, session) == ["Morsel"]


@pytest.mark.requirement("SCORE-004")
@pytest.mark.parametrize("words", [["flattery"], []])
async def test_looking_for_words_earns_its_points(app: App, words: list[str]) -> None:
    session = await read(app, 0, words)

    view = await view_of(app, session)

    assert view.quiz is not None
    assert view.quiz.score is not None
    assert Part("unknown_words", 5) in view.quiz.score.parts


@pytest.mark.requirement("WORD-005")
async def test_each_word_of_the_passage_is_explained_and_asked(app: App) -> None:
    session = await read(app, 0, ["Flattery", "morsel"])

    view = await view_of(app, session)
    questions = await word_questions(app, session)

    assert app.assessor.assessed[-1].words == ("Flattery", "morsel")
    assert [question.kind for question in questions] == ["word", "word"]
    named = [view.words[question.word] for question in questions if question.word is not None]
    assert [(each.text, each.session) for each in named] == [
        ("Flattery", session),
        ("morsel", session),
    ]
    assert all(each.explanation for each in named)
    assert [question.quote for question in questions] == [
        SENTENCE,
        "It dropped a morsel of cheese.",
    ]


@pytest.mark.requirement("WORD-005")
async def test_word_questions_come_after_the_others(app: App) -> None:
    session = await read(app, 0, ["morsel"], goals=("vocabulary", "comprehension"))

    view = await view_of(app, session)

    assert view.quiz is not None
    assert [each.question.kind for each in view.quiz.questions] == [
        "basic",
        "basic",
        "basic",
        "inferential",
        "inferential",
        "word",
    ]


@pytest.mark.requirement("WORD-005")
async def test_a_word_that_the_passage_does_not_hold_is_not_sent(app: App) -> None:
    session = await read(app, 0, ["owl", "morsel"])

    assert app.assessor.assessed[-1].words == ("morsel",)
    # The other one is explained in general (WORD-017).
    assert [question.quote for question in await word_questions(app, session)] == [
        "It dropped a morsel of cheese.",
        "",
    ]
    assert recorded(app, session) == ["owl", "morsel"]


def drafted(
    word: str = "morsel",
    explanation: str = "A small piece.",
    quote: str = "It dropped a morsel of cheese.",
    options: tuple[str, str, str] = ("a small piece", "a song", "a hat"),
) -> WordDraft:
    return WordDraft(
        word,
        explanation,
        QuestionDraft(f"What does {word} mean here?", options, 0, quote, "word"),
    )


@pytest.mark.requirement("WORD-005")
@pytest.mark.parametrize(
    "written",
    [
        [],
        [drafted(quote="A morsel fell out of the sky.")],
        [drafted(quote=SENTENCE)],
        [drafted(options=("a piece", "a piece", "a hat"))],
        [drafted(word="cheese")],
        [drafted(explanation="  ")],
    ],
    ids=["missing", "quote not there", "quote without the word", "two equal", "not asked", "blank"],
)
async def test_an_unusable_entry_leaves_that_word_without_one(
    app: App, written: list[WordDraft]
) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["morsel"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [Judgement([], [basic] * 3, "model-a", "assessment-3", written)]

    outcome = await assess(app, session)

    assert outcome == Assessed(session)
    assert await word_questions(app, session) == []
    assert (await collected(app)).words[0].explanation is None


@pytest.mark.requirement("WORD-005", "ASM-015")
async def test_explained_words_do_not_make_up_for_too_few_basic_questions(app: App) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["morsel"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [Judgement([], [basic] * 2, "model-a", "assessment-3", [drafted()])]

    outcome = await assess(app, session)

    assert outcome == Postponed(session, "assessment_unusable", 1)
    assert (await collected(app)).words[0].explanation is None


@pytest.mark.requirement("WORD-005", "ASM-014")
async def test_a_reading_session_without_text_gets_no_question_of_a_word(app: App) -> None:
    session = await stopped(app, 0)
    _ = await hand_in(app, session, ["morsel"])

    outcome = await assess(app, session)

    assert outcome == Dropped(session)
    assert app.assessor.assessed == []


@pytest.mark.requirement("WORD-004")
async def test_a_word_is_asked_again_in_a_later_reading_session(app: App) -> None:
    first = await read(app, 0, ["morsel"])

    later = await read(app, 1, [], text=OTHER_PAGE)

    (question,) = await word_questions(app, later)
    (before,) = await word_questions(app, first)
    view = await view_of(app, later)
    assert question.word == before.word
    assert question.id != before.id
    assert sorted(question.options) == sorted(before.options)
    assert question.word is not None
    assert view.words[question.word].session == first


@pytest.mark.requirement("QUIZ-001", "WORD-004")
async def test_a_word_that_is_asked_again_keeps_the_quote_of_its_own_passage(app: App) -> None:
    _ = await read(app, 0, ["morsel"])

    later = await read(app, 1, [], text=OTHER_PAGE)

    (question,) = await word_questions(app, later)
    assert question.quote == "It dropped a morsel of cheese."
    assert "morsel" not in OTHER_PAGE


@pytest.mark.requirement("WORD-004")
async def test_a_word_of_a_reading_session_without_a_photo_is_not_asked_again(app: App) -> None:
    _ = await read(app, 0, ["morsel"], text=None)

    later = await read(app, 1, [])

    assert await word_questions(app, later) == []


@pytest.mark.requirement("WORD-004")
async def test_a_reading_session_without_a_photo_asks_no_word_again(app: App) -> None:
    _ = await read(app, 0, ["morsel"])

    later = await read(app, 1, [], text=None)

    view = await view_of(app, later)
    assert view.quiz is not None
    assert view.quiz.questions == []


@pytest.mark.requirement("WORD-011")
async def test_a_hand_in_that_tells_nothing_of_words_asks_none_again(app: App) -> None:
    _ = await read(app, 0, ["morsel"])

    later = await read(app, 1, None)

    assert await word_questions(app, later) == []


@pytest.mark.requirement("WORD-011")
async def test_a_reading_session_without_the_goal_asks_no_word_again(app: App) -> None:
    _ = await read(app, 0, ["morsel"])

    later = await read(app, 1, [], goals=("comprehension",))

    assert await word_questions(app, later) == []


@pytest.mark.requirement("WORD-003")
async def test_a_word_answered_right_when_asked_again_is_learned_and_not_asked_more(
    app: App,
) -> None:
    first = await read(app, 0, ["morsel"])
    await answer(app, first)
    assert (await collected(app)).learned == 0

    second = await read(app, 1, [])
    await answer(app, second)
    third = await read(app, 2, [])

    found = await collected(app)
    assert (found.total, found.learned) == (1, 1)
    assert [each.learned for each in found.words] == [True]
    assert await word_questions(app, third) == []


@pytest.mark.requirement("SES-022")
async def test_a_later_summary_keeps_the_named_words_and_their_questions(app: App) -> None:
    session = await read(app, 0, ["morsel"])
    asked = await word_questions(app, session)

    added = await app.reading.submit_summary(
        READER, session, "A crow drops a cheese.", START + timedelta(minutes=30), [("fox", "typed")]
    )

    assert isinstance(added, ReadingSessionView)
    assert recorded(app, session) == ["morsel"]
    assert await word_questions(app, session) == asked
    assert app.database.pending_assessments() == []


@pytest.mark.requirement("SES-022")
async def test_after_an_answer_to_a_word_question_no_summary_is_added(app: App) -> None:
    session = await read(app, 0, ["morsel"])
    await answer(app, session)
    answered = await view_of(app, session)

    refused = await app.reading.submit_summary(
        READER, session, "A crow drops a cheese.", START + timedelta(minutes=30)
    )

    assert refused == Rejected("reading_session_not_awaiting_summary")
    assert await view_of(app, session) == answered


@pytest.mark.requirement("WORD-004")
async def test_a_wrong_answer_asks_the_word_again_another_day(app: App) -> None:
    _ = await read(app, 0, ["morsel"])
    second = await read(app, 1, [])
    await answer(app, second, right=False)

    third = await read(app, 2, [])

    assert len(await word_questions(app, third)) == 1


@pytest.mark.requirement("STAT-009")
async def test_the_statistics_count_the_words_learned_up_to_each_reading_session(
    app: App,
) -> None:
    _ = await read(app, 0, ["morsel"])
    second = await read(app, 1, [])
    await answer(app, second)
    _ = await read(app, 2, [])

    found = await app.statistics.over_time(Account(READER, AccountName("R"), "reader"))

    learned = [
        next((each for each in one.statistics if each.key == "words_learned"), None)
        for one in found
    ]
    assert learned == [None, Statistic("words_learned", 1), Statistic("words_learned", 1)]


async def book_statistics(app: App, book: BookId) -> dict[str, int]:
    """The book progress of the reader."""
    found = await app.statistics.book_progress(Account(READER, AccountName("R"), "reader"), book)
    assert not isinstance(found, Rejected)
    return {each.key: each.value for each in found}


async def finished_statistics(app: App, book: BookId) -> dict[str, int]:
    found = await app.statistics.finished_books(Account(READER, AccountName("R"), "reader"))
    (finished,) = [each for each in found if each.book == book]
    return {each.key: each.value for each in finished.statistics}


async def finish(app: App, book: BookId, day: int) -> None:
    assert await app.reading.finish_book(READER, book, START + timedelta(days=day)) is None


@pytest.mark.requirement("SES-016")
async def test_a_book_has_the_same_numbers_before_and_after_its_finish(app: App) -> None:
    book = await add_book(app)
    _ = await read_in(app, book, 0, ["morsel"])
    second = await read_in(app, book, 2, [])
    await answer(app, second)
    before = await book_statistics(app, book)

    await finish(app, book, 3)

    assert await finished_statistics(app, book) == before
    assert (before["days_read"], before["average_pages"], before["words_learned"]) == (2, 1, 1)


@pytest.mark.requirement("SES-016")
async def test_a_word_of_a_book_that_is_learned_in_the_next_book_counts(app: App) -> None:
    book = await add_book(app)
    _ = await read_in(app, book, 0, ["morsel"])
    await finish(app, book, 1)
    assert "words_learned" not in await finished_statistics(app, book)

    later = await read(app, 2, [])
    await answer(app, later)

    assert (await finished_statistics(app, book))["words_learned"] == 1


@pytest.mark.requirement("SES-016")
async def test_a_second_finish_counts_the_words_of_the_second_reading_only(app: App) -> None:
    book = await add_book(app)
    _ = await read_in(app, book, 0, ["morsel"])
    later = await read(app, 1, [])
    await answer(app, later)
    await finish(app, book, 2)
    assert (await finished_statistics(app, book))["words_learned"] == 1
    _ = await read_in(app, book, 3, [])

    await finish(app, book, 4)

    assert "words_learned" not in await finished_statistics(app, book)


async def suggestions(app: App, session: ReadingSessionId) -> Suggestions:
    found = await app.words.suggestions(READER, session)
    assert isinstance(found, Suggestions)
    return found


@pytest.mark.requirement("WORD-006")
async def test_a_reader_is_suggested_the_underlined_and_the_hard_words(app: App) -> None:
    app = searching(app)
    app.underline_finder.answer = ["morsel"]
    app.finder.answer = ["flattery", "morsel", "Flattery!", "owl", "pleased"]
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)

    found = await suggestions(app, session)

    assert found == Suggestions(underlined=["morsel"], suggested=["flattery", "pleased"])
    assert app.finder.asked == [("en", [PAGE], 12, None)]


@pytest.mark.requirement("TIER-001")
async def test_hard_words_are_asked_for_the_ages_of_a_lower_given_tier(app: App) -> None:
    async with app.database.begin() as work:
        await work.accounts.set_tier(READER, None, "starter")
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)

    _ = await suggestions(app, session)

    assert app.finder.asked == [("en", [PAGE], 0, 8)]


@pytest.mark.requirement("WORD-006")
async def test_nine_hard_words_give_eight(app: App) -> None:
    text = "one two three four five six seven eight nine"
    app.finder.answer = text.split()
    session = await stopped(app, 0)
    await photograph(app, session, text)

    assert (await suggestions(app, session)).suggested == text.split()[:8]


@pytest.mark.requirement("WORD-006")
async def test_a_learned_word_is_not_suggested(app: App) -> None:
    _ = await read(app, 0, ["morsel"])
    second = await read(app, 1, [])
    await answer(app, second)
    app.finder.answer = ["morsel", "flattery"]
    session = await stopped(app, 2)
    await photograph(app, session, PAGE)

    assert (await suggestions(app, session)).suggested == ["flattery"]


@pytest.mark.requirement("WORD-006")
async def test_without_the_assessment_worker_the_underlined_words_remain(app: App) -> None:
    app = searching(app)
    app.underline_finder.answer = ["morsel"]
    app.finder.answer = Rejected("hard_words_unavailable")
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)

    assert await suggestions(app, session) == Suggestions(underlined=["morsel"], suggested=[])


@pytest.mark.requirement("WORD-006")
@pytest.mark.parametrize("goals", [VOCABULARY, ()])
async def test_without_text_or_the_goal_no_word_is_asked_for(
    app: App, goals: tuple[Skill, ...]
) -> None:
    session = await stopped(app, 0, goals=goals)
    if not goals:
        await photograph(app, session, PAGE)

    assert await suggestions(app, session) == Suggestions()
    assert app.finder.asked == []


@pytest.mark.requirement("SES-004")
async def test_another_account_gets_no_suggestion(app: App) -> None:
    session = await stopped(app, 0)

    found = await app.words.suggestions(OTHER_READER, session)

    assert found == Rejected("reading_session_unknown")


def searching(app: App, *, on: bool = True) -> App:
    return replace(app, reading=replace(app.reading, find_underlines=on))


def stored_underlines(app: App) -> Sequence[tuple[str, ...]]:
    return [scan.underlined for scan in app.database.state.scans.values()]


@pytest.mark.requirement("WORD-007")
async def test_the_search_for_underlines_follows_its_switch(app: App) -> None:
    assert app.reading.find_underlines is False or FIND_UNDERLINES
    app.underline_finder.answer = ["morsel"]
    off = searching(app, on=False)
    session = await stopped(off, 0)

    await photograph(off, session, PAGE)

    assert app.underline_finder.photos == []
    assert stored_underlines(app) == [()]


@pytest.mark.requirement("WORD-007")
async def test_without_the_goal_no_underline_is_looked_for(app: App) -> None:
    app = searching(app)
    session = await stopped(app, 0, goals=("comprehension",))

    await photograph(app, session, PAGE)

    assert app.underline_finder.photos == []


@pytest.mark.requirement("WORD-007")
async def test_the_underlined_words_of_the_pages_are_stored_with_the_scan(app: App) -> None:
    app = searching(app)
    app.underline_finder.answer = ["morsel", "owl", "Morsel.", "..."]
    session = await stopped(app, 0)

    await photograph(app, session, PAGE)

    assert stored_underlines(app) == [("morsel",)]
    assert len(app.underline_finder.photos) == 1


@pytest.mark.requirement("WORD-007")
async def test_a_search_without_an_answer_stores_the_pages(app: App) -> None:
    app = searching(app)
    app.underline_finder.answer = Rejected("underlines_unavailable")
    session = await stopped(app, 0)

    await photograph(app, session, PAGE)

    (scan,) = app.database.state.scans.values()
    assert (len(scan.pages), scan.underlined) == (1, ())


class RejectingPageReader(PageReader):
    """Gives the search beside it a turn to start, then rejects."""

    @override
    async def read(
        self, photo: Photo, language: Language
    ) -> ReadPages | Rejected[PageReaderRejection]:
        await asyncio.sleep(0)
        return Rejected("page_reading_unavailable")


@pytest.mark.requirement("WORD-007")
async def test_a_rejected_page_reading_answers_at_once_and_cancels_the_search(app: App) -> None:
    app = searching(app)
    cancelled = asyncio.Event()

    async def search_on() -> None:
        try:
            await asyncio.sleep(60)
        finally:
            cancelled.set()

    app.underline_finder.observe = search_on
    session = await stopped(app, 0)

    app = replace(app, reading=replace(app.reading, page_reader=RejectingPageReader()))
    async with asyncio.timeout(5):
        found = await app.reading.scan(READER, session, ScanId(UUID(int=1)), PHOTO, app.clock.now())
        _ = await cancelled.wait()

    assert found == Rejected("page_reading_unavailable")


@pytest.mark.requirement("WORD-007", "SCAN-010")
async def test_a_removed_photo_takes_its_underlines_along(app: App) -> None:
    app = searching(app)
    app.underline_finder.answer = ["morsel"]
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)

    _ = await app.reading.remove_scan(READER, session, ScanId(UUID(int=session.int * 1000 + 1)))

    assert stored_underlines(app) == [()]


@pytest.mark.requirement("WORD-007", "SCAN-004")
async def test_a_repeated_photo_looks_for_nothing(app: App) -> None:
    app = searching(app)
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)

    await photograph(app, session, PAGE)

    assert len(app.underline_finder.photos) == 1


@pytest.mark.requirement("WORD-008")
async def test_the_collection_holds_each_word_once_with_its_newest_explanation(app: App) -> None:
    book = await add_book(app)
    _ = await read_in(app, book, 0, ["morsel"])
    _ = await read_in(app, book, 1, ["flattery"])
    newest = await read_in(app, book, 2, ["Morsel"])

    found = await collected(app)

    assert [(each.text, each.explanation is None) for each in found.words] == [
        ("Morsel", False),
        ("flattery", False),
    ]
    (first, _) = found.words
    assert (first.book, first.language, first.quote, first.page) == (
        book,
        "en",
        "It dropped a morsel of cheese.",
        12,
    )
    assert first.id == app.database.state.named[newest].words[0].id


@pytest.mark.requirement("WORD-008")
async def test_the_collection_is_told_a_hundred_at_a_time(app: App) -> None:
    for day in range(21):
        session = await stopped(app, day)
        number = 1 if day == 20 else 5
        _ = await hand_in(app, session, [f"word {day} {'abcde'[each]}" for each in range(number)])

    first = await collected(app)
    second = await collected(app, page=2)

    assert (first.total, len(first.words), len(second.words)) == (101, 100, 1)


@pytest.mark.requirement("WORD-008")
async def test_another_account_sees_no_word(app: App) -> None:
    _ = await read(app, 0, ["morsel"])

    assert await collected(app, OTHER_READER) == CollectionPage((), total=0, learned=0)


@pytest.mark.requirement("WORD-008", "BOOK-017")
async def test_a_deleted_book_takes_its_words_along(app: App) -> None:
    book = await add_book(app)
    _ = await read_in(app, book, 0, ["morsel"])
    account = Account(READER, AccountName("R"), "reader")

    assert await app.books.delete(account, book) is None

    assert (await collected(app)).total == 0


async def asked_words(app: App, session: ReadingSessionId) -> Sequence[str]:
    """The words that the word questions of a reading session name."""
    view = await view_of(app, session)
    questions = await word_questions(app, session)
    return [view.words[each.word].text for each in questions if each.word is not None]


async def collection_texts(app: App) -> Sequence[str]:
    return [each.text for each in (await collected(app)).words]


def near_matches(app: App, session: ReadingSessionId) -> Sequence[str | None]:
    """For each word of the hand-in, the near match that is stored with its explanation."""
    stored = app.database.state.explanations
    words = app.database.state.named[session].words
    return [stored[each.id].near_match if each.id in stored else None for each in words]


@pytest.mark.requirement("WORD-005", "WORD-013")
async def test_a_typing_mistake_is_asked_as_the_word_of_the_book(app: App) -> None:
    session = await read(app, 0, ["morsels"])

    assert app.assessor.assessed[-1].words == ("morsel",)
    assert await asked_words(app, session) == ["morsel"]
    assert near_matches(app, session) == ["morsel"]
    assert recorded(app, session) == ["morsels"]
    (word,) = (await collected(app)).words
    assert (word.text, word.explanation) == ("morsel", "What morsel means.")


@pytest.mark.requirement("WORD-005")
async def test_a_word_of_the_passage_is_asked_as_it_was_typed(app: App) -> None:
    session = await read(app, 0, ["Morsel"])

    assert app.assessor.assessed[-1].words == ("Morsel",)
    assert near_matches(app, session) == [None]


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize("way", ["underlined", "suggested"])
async def test_only_a_typed_word_gets_a_near_match(app: App, way: Way) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["morsels"], way=way)

    _ = await assess(app, session)

    assert app.assessor.assessed[-1].words == ()
    assert [question.quote for question in await word_questions(app, session)] == [""]
    assert near_matches(app, session) == [None]


@pytest.mark.requirement("WORD-005", "WORD-012")
async def test_a_photo_that_is_read_after_the_hand_in_gives_the_near_match(app: App) -> None:
    session = await stopped(app, 0)
    _ = await hand_in(app, session, ["morsels"])
    await photograph(app, session, PAGE)

    _ = await assess(app, session)

    assert await asked_words(app, session) == ["morsel"]


@pytest.mark.requirement("WORD-012")
@pytest.mark.parametrize(
    ("typed", "text"),
    [("elephant", PAGE), ("morsal", "A morsel is not a mortal.")],
    ids=["near nothing", "a tie"],
)
async def test_a_word_without_a_near_match_stays_as_typed(app: App, typed: str, text: str) -> None:
    session = await read(app, 0, [typed], text=text)

    assert app.assessor.assessed[-1].words == ()
    assert [question.quote for question in await word_questions(app, session)] == [""]
    assert near_matches(app, session) == [None]
    (word,) = (await collected(app)).words
    assert (word.text, word.explanation) == (typed, f"What {typed} usually means.")


@pytest.mark.requirement("WORD-013")
async def test_without_a_usable_entry_nothing_is_taken(app: App) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["morsels"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [Judgement([], [basic] * 3, "model-a", "assessment-4", [])]

    _ = await assess(app, session)

    assert await collection_texts(app) == ["morsels"]


@pytest.mark.requirement("WORD-005", "WORD-012")
@pytest.mark.parametrize(
    ("typed", "printed", "text"),
    [
        ("sudenly", "suddenly", "The beetle sat still...suddenly it was gone."),
        ("suddenly", "suddenly", "The beetle sat still\u2026suddenly it was gone."),
        ("seahorze", "sea-horse", "A blue sea-horse--and a crab."),
    ],
    ids=["a typing mistake", "as printed", "two hyphens"],
)
async def test_a_word_beside_a_mark_without_spaces_is_explained(
    app: App, typed: str, printed: str, text: str
) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, text)
    _ = await hand_in(app, session, [typed])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, text)
    written = [drafted(word=printed, quote=text)]
    app.assessor.answers = [Judgement([], [basic] * 3, "model-a", "assessment-4", written)]

    _ = await assess(app, session)

    assert app.assessor.assessed[-1].words == (printed,)
    assert await asked_words(app, session) == [printed]
    assert near_matches(app, session) == [printed]


@pytest.mark.requirement("WORD-005", "WORD-013")
async def test_one_word_that_is_named_twice_in_a_hand_in_is_asked_once(app: App) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    at = START + timedelta(minutes=25)
    named: GivenWords = [("flatery", "typed"), ("Flattery", "underlined")]
    _ = await app.reading.complete_without_summary(READER, session, at, named)

    _ = await assess(app, session)

    assert app.assessor.assessed[-1].words == ("flattery",)
    assert await asked_words(app, session) == ["flattery"]
    assert near_matches(app, session) == ["flattery", None]
    found = await collected(app)
    assert (found.total, found.words[0].explanation) == (1, "What flattery means.")


@pytest.mark.requirement("WORD-013")
async def test_a_word_that_is_asked_again_is_the_word_of_the_book(app: App) -> None:
    first = await read(app, 0, ["morsels"])

    later = await read(app, 1, [], text=OTHER_PAGE)

    assert await asked_words(app, first) == ["morsel"]
    assert await asked_words(app, later) == ["morsel"]


@pytest.mark.requirement("WORD-003", "WORD-013")
async def test_a_learned_word_that_is_typed_wrongly_stays_learned(app: App) -> None:
    _ = await read(app, 0, ["morsel"])
    second = await read(app, 1, [])
    await answer(app, second)

    _ = await read(app, 2, ["morsels"])

    found = await collected(app)
    assert (found.total, found.learned) == (1, 1)


@pytest.mark.requirement("WORD-003", "WORD-013")
async def test_a_word_that_was_typed_wrongly_is_learned_under_the_word_of_the_book(
    app: App,
) -> None:
    _ = await read(app, 0, ["morsels"])
    second = await read(app, 1, [])
    await answer(app, second)

    found = await collected(app)

    assert [(each.text, each.learned) for each in found.words] == [("morsel", True)]


@pytest.mark.requirement("WORD-011", "WORD-013")
async def test_a_near_match_is_not_asked_again_without_word_questions(app: App) -> None:
    _ = await read(app, 0, ["morsels"])

    later = await read(app, 1, None)

    assert await word_questions(app, later) == []


@pytest.mark.requirement("WORD-004", "WORD-013")
async def test_a_word_named_again_with_a_typing_mistake_is_asked_once(app: App) -> None:
    first = await read(app, 0, ["flattery"])

    second = await read(app, 1, ["flatery"])

    (question,) = await word_questions(app, second)
    assert question.word == app.database.state.named[second].words[0].id
    assert question.word != app.database.state.named[first].words[0].id
    await answer(app, second)
    found = await collected(app)
    assert (found.total, found.learned) == (1, 0)

    third = await read(app, 2, [])
    assert await asked_words(app, third) == ["flattery"]
    await answer(app, third)
    assert (await collected(app)).learned == 1


@pytest.mark.requirement("WORD-004", "WORD-013")
@pytest.mark.parametrize("later", ["flattery", "flatery"])
async def test_a_word_typed_wrongly_before_and_named_again_is_asked_once(
    app: App, later: str
) -> None:
    _ = await read(app, 0, ["flatery"])

    second = await read(app, 1, [later])

    (question,) = await word_questions(app, second)
    assert question.word == app.database.state.named[second].words[0].id
    assert await collection_texts(app) == ["flattery"]


@pytest.mark.requirement("WORD-004", "WORD-013")
async def test_a_typing_mistake_that_gets_no_entry_is_a_word_of_its_own(app: App) -> None:
    first = await read(app, 0, ["flattery"])
    session = await stopped(app, 1)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["flatery"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [Judgement([], [basic] * 3, "model-a", "assessment-4", [])]

    _ = await assess(app, session)

    (question,) = await word_questions(app, session)
    assert question.word == app.database.state.named[first].words[0].id
    found = await collected(app)
    assert [(each.text, each.explanation) for each in found.words] == [
        ("flatery", None),
        ("flattery", "What flattery means."),
    ]
    await answer(app, session)
    found = await collected(app)
    assert [(each.text, each.learned) for each in found.words] == [
        ("flatery", False),
        ("flattery", True),
    ]


@pytest.mark.requirement("WORD-004", "WORD-013")
async def test_a_typing_mistake_holds_back_no_other_word_that_is_due(app: App) -> None:
    _ = await read(app, 0, ["flattery", "morsel"])

    second = await read(app, 1, ["flatery"])

    assert await asked_words(app, second) == ["flattery", "morsel"]


async def explanation_of(app: App, text: str) -> tuple[str | None, str | None, BookId]:
    """The explanation, the quote and the book that the collection gives a word."""
    (word,) = [each for each in (await collected(app)).words if each.text == text]
    return word.explanation, word.quote, word.book


@pytest.mark.requirement("WORD-017")
@pytest.mark.parametrize("way", ["typed", "underlined", "suggested"])
async def test_a_word_that_the_passage_lacks_is_explained_and_asked_in_general(
    app: App, way: Way
) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["quondam", "morsel"], way=way)

    _ = await assess(app, session)

    request = app.assessor.assessed[-1]
    assert (request.words, request.general_words) == (("morsel",), ("quondam",))
    (of_passage, general) = await word_questions(app, session)
    assert of_passage.quote == "It dropped a morsel of cheese."
    assert (general.quote, general.page) == ("", None)
    assert general.word == app.database.state.named[session].words[0].id
    assert general.word is not None
    explanation, quote, _ = await explanation_of(app, "quondam")
    assert (explanation, quote) == ("What quondam usually means.", None)
    assert app.database.state.explanations[general.word].page is None


@pytest.mark.requirement("WORD-017")
@pytest.mark.parametrize(
    ("typed", "text", "general"),
    [
        ("morsal", "A morsel is not a mortal.", ("morsal",)),
        ("elephant", PAGE, ("elephant",)),
        ("morsels", PAGE, ()),
    ],
    ids=["a tie", "near nothing", "a near match"],
)
async def test_a_word_is_explained_in_general_only_without_a_near_match(
    app: App, typed: str, text: str, general: tuple[str, ...]
) -> None:
    _ = await read(app, 0, [typed], text=text)

    assert app.assessor.assessed[-1].general_words == general


def general_drafted(
    word: str = "quondam",
    explanation: str = "Once so.",
    options: tuple[str, str, str] = ("former", "a song", "a hat"),
) -> WordDraft:
    return WordDraft(
        word,
        explanation,
        QuestionDraft(f"What does {word} mean?", options, 0, "", "word"),
    )


@pytest.mark.requirement("WORD-017", "QUIZ-001")
@pytest.mark.parametrize(
    "written",
    [
        [],
        [general_drafted(explanation="  ")],
        [general_drafted(options=("former", "former", "a hat"))],
        [general_drafted(word="fardel")],
    ],
    ids=["missing", "blank", "two equal", "another word"],
)
async def test_an_unusable_general_entry_leaves_that_word_without_one(
    app: App, written: list[WordDraft]
) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["quondam"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [
        Judgement([], [basic] * 3, "model-a", "assessment-5", general_words=written)
    ]

    outcome = await assess(app, session)

    assert outcome == Assessed(session)
    assert await word_questions(app, session) == []
    assert (await collected(app)).words[0].explanation is None


@pytest.mark.requirement("WORD-017", "ASM-015")
async def test_general_words_do_not_make_up_for_too_few_basic_questions(app: App) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, PAGE)
    _ = await hand_in(app, session, ["quondam"])
    basic = QuestionDraft("Who?", ("a", "b", "c"), 0, "The crow was pleased")
    app.assessor.answers = [
        Judgement([], [basic] * 2, "model-a", "assessment-5", general_words=[general_drafted()])
    ]

    outcome = await assess(app, session)

    assert outcome == Postponed(session, "assessment_unusable", 1)
    assert (await collected(app)).words[0].explanation is None


@pytest.mark.requirement("WORD-017", "ASM-014")
async def test_a_reading_session_without_text_gets_no_general_explanation(app: App) -> None:
    session = await stopped(app, 0)
    _ = await hand_in(app, session, ["quondam"])

    assert await assess(app, session) == Dropped(session)

    assert app.assessor.assessed == []
    assert (await collected(app)).words[0].explanation is None


@pytest.mark.requirement("WORD-017", "WORD-005")
async def test_a_photo_before_the_assessment_gives_the_explanation_of_the_sentence(
    app: App,
) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, OTHER_PAGE)
    _ = await hand_in(app, session, ["morsel"])
    await photograph(app, session, PAGE, number=2)

    _ = await assess(app, session)

    assert app.assessor.assessed[-1].general_words == ()
    assert (await explanation_of(app, "morsel"))[1] == "It dropped a morsel of cheese."


@pytest.mark.requirement("WORD-017", "ASM-014")
async def test_a_photo_while_the_answer_is_made_makes_it_stale(app: App) -> None:
    session = await stopped(app, 0)
    await photograph(app, session, OTHER_PAGE)
    _ = await hand_in(app, session, ["morsel"])
    models = ScriptedRawAnswerModels()

    async def add_page() -> None:
        models.observe = None
        await photograph(app, session, PAGE, number=2)

    models.observe = add_page
    racing = replace(app, assessment=replace(app.assessment, raw_models=models))

    assert await assess(racing, session) == Stale(session)
    assert (await collected(app)).words[0].explanation is None
    assert await racing.assessment.assess_next() == Assessed(session)

    assert [each.general_words for each in models.assessed] == [("morsel",), ()]
    assert models.assessed[-1].words == ("morsel",)
    assert (await explanation_of(app, "morsel"))[1] == "It dropped a morsel of cheese."


@pytest.mark.requirement("WORD-017")
async def test_a_photo_after_the_assessment_changes_nothing(app: App) -> None:
    session = await read(app, 0, ["morsel"], text=OTHER_PAGE)

    await photograph(app, session, PAGE, number=2)

    assert await app.assessment.assess_next() is None
    assert (await explanation_of(app, "morsel"))[:2] == ("What morsel usually means.", None)


@pytest.mark.requirement("WORD-003", "WORD-004", "WORD-017")
async def test_a_general_question_is_asked_again_and_the_word_can_be_learned(app: App) -> None:
    first = await read(app, 0, ["quondam"])
    await answer(app, first)
    assert (await collected(app)).learned == 0

    later = await read(app, 1, [], text=OTHER_PAGE)

    (question,) = await word_questions(app, later)
    assert (question.quote, question.page) == ("", None)
    await answer(app, later)
    assert (await collected(app)).learned == 1


@pytest.mark.requirement("WORD-004", "WORD-008", "WORD-017")
async def test_a_word_of_a_sentence_that_is_named_without_its_page_is_asked_in_general(
    app: App,
) -> None:
    first = await read(app, 0, ["morsel"])
    sentence = await explanation_of(app, "morsel")
    _ = await read(app, 1, ["morsel"], text=OTHER_PAGE)

    third = await read(app, 2, [], text=OTHER_PAGE)

    (question,) = await word_questions(app, third)
    assert question.quote == ""
    assert await explanation_of(app, "morsel") == sentence
    assert sentence[2] == (await view_of(app, first)).session.book
    await answer(app, third)
    assert (await collected(app)).learned == 1


@pytest.mark.requirement("WORD-004", "WORD-008", "WORD-017")
async def test_a_word_named_without_its_page_and_then_in_a_sentence_keeps_the_sentence(
    app: App,
) -> None:
    _ = await read(app, 0, ["morsel"], text=OTHER_PAGE)
    second = await read(app, 1, ["morsel"])

    third = await read(app, 2, [], text=OTHER_PAGE)

    (question,) = await word_questions(app, third)
    assert question.quote == "It dropped a morsel of cheese."
    _, quote, book = await explanation_of(app, "morsel")
    assert (quote, book) == (question.quote, (await view_of(app, second)).session.book)


@pytest.mark.requirement("WORD-008")
async def test_of_two_general_explanations_the_collection_shows_the_newest(app: App) -> None:
    _ = await read(app, 0, ["quondam"])
    second = await read(app, 1, ["Quondam"])

    explanation, quote, book = await explanation_of(app, "Quondam")

    assert (explanation, quote) == ("What Quondam usually means.", None)
    assert book == (await view_of(app, second)).session.book


@pytest.mark.requirement("WORD-011", "WORD-017")
async def test_a_hand_in_that_tells_nothing_of_words_gets_no_general_word(app: App) -> None:
    session = await read(app, 0, None)

    assert app.assessor.assessed[-1].general_words == ()
    assert await word_questions(app, session) == []
