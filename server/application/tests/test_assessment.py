from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal, override
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    ScriptedAssessor,
    ScriptedPageReader,
    scripted_judgement,
)
from dogear_application.assessment import (
    ATTEMPT_TIME_LIMIT,
    FIRST_RETRY_DELAY,
    MOST_ATTEMPTS,
    Assessed,
    AssessmentOutcome,
    AssessmentUseCases,
    Dropped,
    GivenUp,
    Postponed,
    Stale,
    Unusable,
)
from dogear_application.books import BookUseCases
from dogear_application.ports import (
    WAIT_FOR_PAGES,
    AssessmentRequest,
    Assessor,
    AssessorRejection,
    Judgement,
    ReadPages,
)
from dogear_application.quiz import QuizView
from dogear_application.reading import ReadingSessionView, ReadingUseCases
from dogear_application.retries import retry_delay
from dogear_derived.score import Score
from dogear_domain.accounts import BirthDate
from dogear_domain.assessment import Finding, QuestionDraft
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, QuestionId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected

READER = AccountId(UUID(int=101))
OTHER_READER = AccountId(UUID(int=102))
SESSION = ReadingSessionId(UUID(int=201))
# The clock of the tests is at 17:00.
NOW = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)
START = NOW - timedelta(hours=1)
PHOTO = b"\xff\xd8\xff\xe0 a page"
PAGE_TEXT = "The fox sat by the river and waited for the crow."
# Words enough for a timer of 20 minutes to be the reading time.
LONG_PAGE = f"{PAGE_TEXT} {'Then it waited on. ' * 300}"
SUMMARY = "A fox waits."
UNAVAILABLE: Rejected[AssessorRejection] = Rejected("assessor_unavailable")
DUTCH = Language("nl")

type Given = Literal["right", "wrong"]


@dataclass(frozen=True, slots=True)
class App:
    """The use cases around one assessment, on one database and one clock."""

    books: BookUseCases
    reading: ReadingUseCases
    assessment: AssessmentUseCases
    database: MemoryDatabase
    clock: FixedClock

    @property
    def assessor(self) -> ScriptedAssessor:
        assessor = self.assessment.assessor
        assert isinstance(assessor, ScriptedAssessor)
        return assessor


@pytest.fixture
def app(
    books: BookUseCases,
    reading: ReadingUseCases,
    assessment: AssessmentUseCases,
    database: MemoryDatabase,
    clock: FixedClock,
) -> App:
    return App(books, reading, assessment, database, clock)


def draft(text: str = "Who waited?", quote: str = "The fox sat by") -> QuestionDraft:
    return QuestionDraft(text, ("the fox", "the crow", "nobody"), 0, quote)


def judgement(findings: int, *drafts: QuestionDraft) -> Judgement:
    found = [Finding("missing", "The wait.", "", "waited for the crow")] * findings
    return Judgement(found, drafts, model="model-a", rubric="assessment-1")


@dataclass(slots=True)
class MeddlingAssessor(Assessor):
    """Does something to the reading session while it is asked, then answers."""

    meddle: Callable[[], Awaitable[None]]
    asked: int = 0

    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        self.asked += 1
        if self.asked == 1:
            await self.meddle()
        return scripted_judgement(request)


@dataclass(slots=True)
class WatchingAssessor(Assessor):
    """Notes what is stored about the pending assessments at the moment it is asked."""

    database: MemoryDatabase
    seen: list[tuple[datetime, int]] = field(default_factory=list)

    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        self.seen = [(due.at, due.attempts) for due in self.database.state.pending.values()]
        return scripted_judgement(request)


async def add_book(app: App) -> Book:
    book = await app.books.add(READER, "The Fox and the Crow", "en", 48)
    assert isinstance(book, Book)
    return book


async def photograph(app: App, number: int, text: str) -> None:
    page_reader = app.reading.page_reader
    assert isinstance(page_reader, ScriptedPageReader)
    page = ReadPage(number=number, text=text, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    scan = ScanId(UUID(int=SESSION.int * 1000 + number))
    _ = await app.reading.scan(READER, SESSION, scan, PHOTO, NOW)


async def hand_in(app: App, summary: str | None, at: datetime) -> None:
    if summary is None:
        _ = await app.reading.complete_without_summary(READER, SESSION, at)
    else:
        _ = await app.reading.submit_summary(READER, SESSION, summary, at)


async def read_session(
    app: App,
    *,
    summary: str | None = SUMMARY,
    text: str | None = PAGE_TEXT,
    minutes: int = 20,
) -> None:
    """A handed-in reading session with a photo of one page, unless `text` is None."""
    book = await add_book(app)
    _ = await app.reading.start(READER, SESSION, book.id, START)
    _ = await app.reading.stop(READER, SESSION, START + timedelta(minutes=minutes))
    if text is not None:
        await photograph(app, 12, text)
    await hand_in(app, summary, START + timedelta(minutes=minutes + 5))


async def set_tier(app: App, born: date) -> None:
    async with app.database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(born), None)


async def quiz(app: App) -> QuizView:
    view = await app.reading.get(READER, SESSION)
    assert isinstance(view, ReadingSessionView)
    assert view.quiz is not None
    return view.quiz


async def complete_pages(app: App) -> None:
    assert await app.reading.pages_complete(READER, SESSION, "nl") is None


@pytest.mark.requirement("ASM-002")
@pytest.mark.parametrize("summary", [SUMMARY, None])
async def test_each_hand_in_makes_an_assessment_pending_for_a_day_later(
    app: App, summary: str | None
) -> None:
    await read_session(app, summary=summary)

    app.clock.advance(WAIT_FOR_PAGES - timedelta(seconds=1))
    too_early = await app.assessment.assess_next()
    app.clock.advance(timedelta(seconds=1))
    due = await app.assessment.assess_next()

    assert timedelta(hours=24) == WAIT_FOR_PAGES
    assert (too_early, due) == (None, Assessed(SESSION))


@pytest.mark.requirement("ASM-002")
@pytest.mark.parametrize("summary", [SUMMARY, None])
async def test_a_repeated_hand_in_queues_no_second_assessment(
    app: App, summary: str | None
) -> None:
    await read_session(app, summary=summary)
    await complete_pages(app)
    _ = await app.assessment.assess_next()

    await hand_in(app, summary, START + timedelta(minutes=25))

    assert app.database.pending_assessments() == []


@pytest.mark.requirement("ASM-013")
async def test_complete_pages_are_assessed_at_once_in_the_app_language(app: App) -> None:
    await read_session(app)

    await complete_pages(app)
    await complete_pages(app)
    outcome = await app.assessment.assess_next()

    assert outcome == Assessed(SESSION)
    assert [request.own for request in app.assessor.assessed] == [DUTCH]


@pytest.mark.requirement("ASM-013")
async def test_complete_pages_of_an_assessed_reading_session_change_nothing(app: App) -> None:
    await read_session(app)
    await complete_pages(app)
    _ = await app.assessment.assess_next()

    await complete_pages(app)

    assert app.database.pending_assessments() == []


@pytest.mark.requirement("ASM-013")
async def test_pages_are_not_complete_before_the_hand_in(app: App) -> None:
    book = await add_book(app)
    _ = await app.reading.start(READER, SESSION, book.id, START)

    refused = await app.reading.pages_complete(READER, SESSION, "nl")

    assert refused == Rejected("reading_session_not_completed")


@pytest.mark.requirement("SES-004")
async def test_another_account_tells_nothing_about_a_reading_session(app: App) -> None:
    await read_session(app)
    await complete_pages(app)
    _ = await app.assessment.assess_next()
    question = (await quiz(app)).questions[0].question.id

    completed = await app.reading.pages_complete(OTHER_READER, SESSION, "nl")
    answered = await app.reading.answer(OTHER_READER, SESSION, question, 0)

    assert completed == answered == Rejected("reading_session_unknown")


async def test_a_language_that_is_no_code_is_refused(app: App) -> None:
    await read_session(app)

    refused = await app.reading.pages_complete(READER, SESSION, "dutch")

    assert refused == Rejected("language_malformed")


@pytest.mark.requirement("ASM-013")
@pytest.mark.parametrize(("account", "own"), [(Language("fr"), "fr"), (None, "en")])
async def test_without_a_told_language_that_of_the_account_or_the_book_is_taken(
    app: App, account: Language | None, own: str
) -> None:
    async with app.database.begin() as work:
        await work.accounts.set_app_language(READER, account)
    await read_session(app)

    app.clock.advance(WAIT_FOR_PAGES)
    _ = await app.assessment.assess_next()

    assert [request.own for request in app.assessor.assessed] == [own]


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(
    ("born", "summary", "ages", "three"),
    [
        (date(2019, 1, 1), SUMMARY, (0, 8), True),
        (date(2016, 1, 1), None, (9, 11), True),
        (date(2010, 1, 1), SUMMARY, (12, None), False),
        (date(2010, 1, 1), None, (12, None), True),
    ],
)
async def test_the_worker_learns_the_passage_the_summary_and_the_ages_of_the_tier(
    app: App, born: date, summary: str | None, ages: tuple[int, int | None], *, three: bool
) -> None:
    await set_tier(app, born)
    await read_session(app, summary=summary)
    await complete_pages(app)

    _ = await app.assessment.assess_next()

    (request,) = app.assessor.assessed
    assert (request.story.parts, request.summary) == ([PAGE_TEXT], summary)
    assert ((request.youngest, request.oldest), request.three_questions) == (ages, three)


@pytest.mark.requirement("ASM-014")
@pytest.mark.parametrize("text", [None, ""])
async def test_a_reading_session_without_text_gets_no_assessment(
    app: App, text: str | None
) -> None:
    await read_session(app, text=text)
    await complete_pages(app)

    outcome = await app.assessment.assess_next()

    assert outcome == Dropped(SESSION)
    assert (app.assessor.assessed, app.database.pending_assessments()) == ([], [])


@pytest.mark.requirement("ASM-014")
async def test_an_answer_for_other_pages_is_not_stored(app: App) -> None:
    await read_session(app)
    await complete_pages(app)

    async def add_a_page() -> None:
        await photograph(app, 13, "The crow came late and sang.")

    meddled = replace(app.assessment, assessor=MeddlingAssessor(add_a_page))

    first = await meddled.assess_next()
    stored = (await quiz(app)).questions
    second = await meddled.assess_next()

    assert (first, second) == (Stale(SESSION), Assessed(SESSION))
    assert stored == []


@pytest.mark.requirement("ASM-003")
@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (UNAVAILABLE, "assessor_unavailable"),
        (replace(judgement(0), model=""), "assessment_model_missing"),
        (judgement(1, draft(quote="nothing of the kind")), "assessment_unusable"),
        (judgement(1), "assessment_unusable"),
    ],
)
async def test_a_failed_assessment_stays_pending_and_waits(
    app: App, answer: Judgement | Rejected[AssessorRejection], code: Unusable
) -> None:
    await set_tier(app, date(2010, 1, 1))
    await read_session(app)
    await complete_pages(app)
    app.assessor.answers.append(answer)

    first = await app.assessment.assess_next()
    too_early = await app.assessment.assess_next()
    app.clock.advance(retry_delay(0, FIRST_RETRY_DELAY))
    later = await app.assessment.assess_next()

    assert first == Postponed(SESSION, code, 1)
    assert (too_early, later) == (None, Assessed(SESSION))


@pytest.mark.requirement("ASM-003")
async def test_the_fifth_failed_attempt_is_the_last(app: App) -> None:
    await read_session(app)
    await complete_pages(app)
    app.assessor.answers.extend([UNAVAILABLE] * MOST_ATTEMPTS)

    outcomes: list[AssessmentOutcome | None] = []
    for _ in range(MOST_ATTEMPTS):
        outcomes.append(await app.assessment.assess_next())
        app.clock.advance(timedelta(hours=2))

    assert MOST_ATTEMPTS == 5
    assert outcomes[-1] == GivenUp(SESSION, "assessor_unavailable", 5)
    assert all(isinstance(each, Postponed) for each in outcomes[:-1])
    assert app.database.pending_assessments() == []
    assert (await quiz(app)).awaited is False


@pytest.mark.requirement("ASM-003")
async def test_an_assessment_whose_last_attempt_never_ended_is_given_up_without_another(
    app: App,
) -> None:
    await read_session(app)
    await complete_pages(app)
    pending = app.database.state.pending
    pending[SESSION] = replace(pending[SESSION], attempts=MOST_ATTEMPTS)

    outcome = await app.assessment.assess_next()

    assert outcome == GivenUp(SESSION, "assessor_unavailable", MOST_ATTEMPTS)
    assert app.assessor.assessed == []


@pytest.mark.requirement("ASM-008")
async def test_the_attempt_is_counted_and_the_wait_is_set_before_the_worker_is_asked(
    app: App,
) -> None:
    await read_session(app)
    await complete_pages(app)
    assessor = WatchingAssessor(app.database)

    _ = await replace(app.assessment, assessor=assessor).assess_next()

    assert assessor.seen == [(app.clock.now() + FIRST_RETRY_DELAY, 1)]
    assert FIRST_RETRY_DELAY > ATTEMPT_TIME_LIMIT


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(
    ("answer", "asked"),
    [
        (judgement(0), 0),
        (judgement(0, draft()), 0),
        (judgement(1, draft(), draft("Where?")), 1),
        (judgement(2, draft(), draft(quote="no such words")), 1),
        (judgement(5, draft(), draft(), draft(), draft()), 3),
    ],
)
async def test_the_highest_tier_is_asked_at_most_once_for_each_finding(
    app: App, answer: Judgement, asked: int
) -> None:
    await set_tier(app, date(2010, 1, 1))
    await read_session(app)
    await complete_pages(app)
    app.assessor.answers.append(answer)

    outcome = await app.assessment.assess_next()

    assert outcome == Assessed(SESSION)
    assert len((await quiz(app)).questions) == asked


@pytest.mark.requirement("QUIZ-003")
async def test_a_lower_tier_is_not_asked_fewer_than_three_questions(app: App) -> None:
    await set_tier(app, date(2019, 1, 1))
    await read_session(app)
    await complete_pages(app)
    app.assessor.answers.append(judgement(0, draft(), draft()))

    outcome = await app.assessment.assess_next()

    assert outcome == Postponed(SESSION, "assessment_unusable", 1)


async def answer_all(app: App, *given: Given) -> None:
    for state, how in zip((await quiz(app)).questions, given, strict=False):
        right = state.question.right
        option = (right + 1) % 3 if how == "wrong" else right
        view = await app.reading.answer(READER, SESSION, state.question.id, option)
        assert isinstance(view, ReadingSessionView)


@pytest.mark.requirement("SCORE-002")
async def test_the_score_grows_once_every_question_is_answered(app: App) -> None:
    await read_session(app, text=LONG_PAGE, minutes=20)
    handed_in = await quiz(app)
    await complete_pages(app)
    _ = await app.assessment.assess_next()

    await answer_all(app, "right", "wrong")
    halfway = await quiz(app)
    await answer_all(app, "right", "wrong", "right")
    done = await quiz(app)

    assert (handed_in.score, handed_in.awaited) == (Score("points", 40, None), True)
    assert (halfway.score, halfway.awaited, halfway.is_open) == (
        Score("points", 40, None),
        False,
        True,
    )
    assert (done.score, done.is_open) == (Score("points", 50, 67), False)


@pytest.mark.requirement("SCORE-002")
async def test_a_reading_session_without_photos_scores_one_and_awaits_no_question(
    app: App,
) -> None:
    await read_session(app, text=None, minutes=40)
    await complete_pages(app)

    found = await quiz(app)

    assert (found.score, found.awaited) == (Score("points", 10, None), False)


@pytest.mark.requirement("SCORE-002")
async def test_while_photos_can_still_come_the_time_waits_and_questions_are_awaited(
    app: App,
) -> None:
    await read_session(app, text=None, minutes=20)

    found = await quiz(app)

    assert (found.score, found.awaited) == (Score("points", 10, None), True)
    assert found.reading_time is None


@pytest.mark.requirement("ASM-003")
async def test_an_attempt_whose_pages_changed_does_not_count(app: App) -> None:
    await read_session(app)
    await complete_pages(app)
    pending = app.database.state.pending
    pending[SESSION] = replace(pending[SESSION], attempts=MOST_ATTEMPTS - 1)

    async def add_a_page() -> None:
        await photograph(app, 13, "The crow came late and sang.")

    meddled = replace(app.assessment, assessor=MeddlingAssessor(add_a_page))

    first = await meddled.assess_next()
    second = await meddled.assess_next()

    assert (first, second) == (Stale(SESSION), Assessed(SESSION))


@pytest.mark.requirement("QUIZ-002")
async def test_a_question_is_answered_once(app: App) -> None:
    await read_session(app)
    await complete_pages(app)
    _ = await app.assessment.assess_next()
    question = (await quiz(app)).questions[0].question.id

    first = await app.reading.answer(READER, SESSION, question, 1)
    again = await app.reading.answer(READER, SESSION, question, 1)
    other = await app.reading.answer(READER, SESSION, question, 2)

    assert first == again
    assert other == Rejected("question_answered")
    assert (await quiz(app)).questions[0].chosen == 1


@pytest.mark.requirement("QUIZ-002")
async def test_a_question_of_no_assessment_is_unknown(app: App) -> None:
    await read_session(app)

    refused = await app.reading.answer(READER, SESSION, QuestionId(UUID(int=9)), 0)

    assert refused == Rejected("question_unknown")
