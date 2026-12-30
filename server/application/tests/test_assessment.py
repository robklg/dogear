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
from dogear_derived.score import Part, Score
from dogear_domain.accounts import BirthDate
from dogear_domain.assessment import Finding, QuestionDraft, QuestionKind
from dogear_domain.books import Book
from dogear_domain.identifiers import AccountId, QuestionId, ReadingSessionId, ScanId
from dogear_domain.language import Language
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import Skill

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


def draft(
    text: str = "Who waited?", quote: str = "The fox sat by", kind: QuestionKind = "basic"
) -> QuestionDraft:
    return QuestionDraft(text, ("the fox", "the crow", "nobody"), 0, quote, kind)


def basics(number: int) -> list[QuestionDraft]:
    return [draft() for _ in range(number)]


def inferentials(number: int, quote: str = "The fox sat by") -> list[QuestionDraft]:
    return [draft("Why?", quote, "inferential") for _ in range(number)]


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
    goals: tuple[Skill, ...] = (),
) -> None:
    """A handed-in reading session with a photo of one page, unless `text` is None."""
    book = await add_book(app)
    _ = await app.reading.start(READER, SESSION, book.id, START, goals=goals)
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


@pytest.mark.parametrize(
    ("born", "summary", "ages"),
    [
        (date(2019, 1, 1), SUMMARY, (0, 8)),
        (date(2016, 1, 1), None, (9, 11)),
        (date(2010, 1, 1), SUMMARY, (12, None)),
        (date(2010, 1, 1), None, (12, None)),
    ],
)
async def test_the_worker_learns_the_passage_the_summary_and_the_ages_of_the_tier(
    app: App, born: date, summary: str | None, ages: tuple[int, int | None]
) -> None:
    await set_tier(app, born)
    await read_session(app, summary=summary)
    await complete_pages(app)

    _ = await app.assessment.assess_next()

    (request,) = app.assessor.assessed
    assert (request.story.parts, request.summary) == ([PAGE_TEXT], summary)
    assert (request.youngest, request.oldest) == ages


@pytest.mark.requirement("TIER-001")
async def test_the_worker_learns_the_ages_of_a_given_tier_below_that_of_the_age(app: App) -> None:
    async with app.database.begin() as work:
        await work.accounts.set_tier(READER, BirthDate(date(2010, 1, 1)), "starter")
    await read_session(app)
    await complete_pages(app)

    _ = await app.assessment.assess_next()

    (request,) = app.assessor.assessed
    assert (request.youngest, request.oldest) == (0, 8)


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


async def kinds(app: App) -> list[QuestionKind]:
    return [state.question.kind for state in (await quiz(app)).questions]


COMPREHENSION: tuple[Skill, ...] = ("comprehension",)


async def assessment_of(
    app: App,
    answer: Judgement | None = None,
    *,
    goals: tuple[Skill, ...] = (),
    summary: str | None = SUMMARY,
) -> AssessmentOutcome | None:
    """One attempt on a handed-in reading session, with this answer of the worker if given."""
    await read_session(app, goals=goals, summary=summary)
    await complete_pages(app)
    if answer is not None:
        app.assessor.answers.append(answer)
    return await app.assessment.assess_next()


@pytest.mark.requirement("QUIZ-005")
@pytest.mark.parametrize(
    "born",
    [date(2019, 1, 1), date(2016, 1, 1), date(2010, 1, 1)],
    ids=["starter", "explorer", "navigator"],
)
@pytest.mark.parametrize(
    ("goals", "inferential"),
    [
        ((), 0),
        (("vocabulary",), 0),
        (("comprehension",), 2),
        (("vocabulary", "comprehension"), 2),
    ],
    ids=["none", "vocabulary", "comprehension", "with_another"],
)
async def test_every_tier_is_asked_by_the_goals_of_the_reading_session(
    app: App, born: date, goals: tuple[Skill, ...], inferential: int
) -> None:
    await set_tier(app, born)

    _ = await assessment_of(app, goals=goals)

    (request,) = app.assessor.assessed
    assert (request.basic_questions, request.inferential_questions) == (3, inferential)
    assert await kinds(app) == ["basic"] * 3 + ["inferential"] * inferential


@pytest.mark.requirement("QUIZ-005")
@pytest.mark.parametrize(
    ("at_start", "later", "inferential"),
    [(("comprehension",), ("vocabulary",), 2), (("vocabulary",), ("comprehension",), 0)],
)
async def test_goals_that_are_chosen_after_the_start_change_no_question(
    app: App, at_start: tuple[Skill, ...], later: tuple[Skill, ...], inferential: int
) -> None:
    await read_session(app, goals=at_start)
    async with app.database.begin() as work:
        await work.accounts.set_goals(READER, later)
    await complete_pages(app)

    _ = await app.assessment.assess_next()

    assert [request.inferential_questions for request in app.assessor.assessed] == [inferential]


@pytest.mark.requirement("ASM-015")
@pytest.mark.parametrize(
    "drafts",
    [
        [*basics(2), *inferentials(2)],
        [*basics(2), draft(quote="no such words"), *inferentials(2)],
        [*basics(3), *inferentials(2, "no such words")],
        basics(3),
    ],
    ids=["two_basic", "an_unquoted_basic", "no_usable_inferential", "no_inferential"],
)
async def test_an_answer_with_too_few_usable_questions_is_unusable(
    app: App, drafts: list[QuestionDraft]
) -> None:
    outcome = await assessment_of(app, judgement(0, *drafts), goals=COMPREHENSION)

    assert outcome == Postponed(SESSION, "assessment_unusable", 1)


@pytest.mark.requirement("ASM-015")
@pytest.mark.parametrize(
    ("goals", "drafts", "inferential"),
    [
        (("comprehension",), [*basics(3), *inferentials(1), *inferentials(1, "no such words")], 1),
        (("comprehension",), [*inferentials(3), *basics(4)], 2),
        ((), basics(3), 0),
        ((), [*basics(3), *inferentials(2)], 0),
    ],
    ids=["one_dropped", "more_than_asked", "none_asked", "none_asked_but_given"],
)
async def test_the_usable_questions_are_taken_basic_first(
    app: App, goals: tuple[Skill, ...], drafts: list[QuestionDraft], inferential: int
) -> None:
    outcome = await assessment_of(app, judgement(0, *drafts), goals=goals)

    assert outcome == Assessed(SESSION)
    assert await kinds(app) == ["basic"] * 3 + ["inferential"] * inferential


@pytest.mark.requirement("QUIZ-006")
async def test_findings_are_told_once_every_question_of_both_kinds_is_answered(app: App) -> None:
    _ = await assessment_of(app, goals=COMPREHENSION)

    told: list[int] = []
    for state in (await quiz(app)).questions:
        told.append(len((await quiz(app)).findings))
        _ = await app.reading.answer(READER, SESSION, state.question.id, 0)

    assert told == [0] * 5
    assert [(each.text, each.page) for each in (await quiz(app)).findings] == [
        ("What was left out.", 12)
    ] * 3


@pytest.mark.requirement("QUIZ-006")
async def test_a_finding_without_a_quote_in_the_passage_is_stored_and_not_told(app: App) -> None:
    found = [
        Finding("missing", "Unquoted.", "", "no such words"),
        Finding("misunderstanding", "No quote.", "A fox", ""),
        Finding("missing", "The wait.", "", "waited for the crow"),
    ]
    _ = await assessment_of(app, Judgement(found, basics(3), model="m", rubric="r"))

    await answer_all(app, "right", "right", "right")

    stored = app.database.state.assessments[SESSION].findings
    assert [(each.text, each.quoted, each.page) for each in stored] == [
        ("Unquoted.", False, None),
        ("No quote.", False, None),
        ("The wait.", True, 12),
    ]
    assert [each.text for each in (await quiz(app)).findings] == ["The wait."]


@pytest.mark.requirement("QUIZ-006")
async def test_without_a_summary_there_is_no_finding(app: App) -> None:
    _ = await assessment_of(app, summary=None)

    await answer_all(app, "right", "right", "right")

    assert app.database.state.assessments[SESSION].findings == ()
    assert (await quiz(app)).findings == ()


def parts(view: QuizView) -> dict[str, int]:
    assert view.score is not None
    return {part.key: part.points for part in view.score.parts}


async def add_summary(app: App) -> ReadingSessionView | Rejected[str]:
    return await app.reading.submit_summary(READER, SESSION, SUMMARY, START + timedelta(minutes=30))


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("SCORE-004")
async def test_a_later_summary_earns_its_points_and_changes_nothing_else(app: App) -> None:
    await read_session(app, summary=None)
    before = await quiz(app)
    scans = dict(app.database.state.scans)
    pending = app.database.pending_assessments()

    added = await add_summary(app)

    assert isinstance(added, ReadingSessionView)
    assert added.quiz is not None
    assert "summary" not in parts(before)
    assert parts(added.quiz) == parts(before) | {"summary": 15}
    assert app.database.pending_assessments() == pending
    assert len(pending) == 1
    assert app.database.state.scans == scans


@pytest.mark.requirement("SES-022")
async def test_an_assessment_that_is_not_made_yet_judges_a_later_summary(app: App) -> None:
    await read_session(app, summary=None)
    _ = await add_summary(app)
    await complete_pages(app)

    _ = await app.assessment.assess_next()

    assert [request.summary for request in app.assessor.assessed] == [SUMMARY]
    assert app.database.state.assessments[SESSION].findings != ()


@pytest.mark.requirement("SES-022")
async def test_an_assessment_that_was_made_stays_when_a_summary_follows(app: App) -> None:
    _ = await assessment_of(app, summary=None, goals=COMPREHENSION)
    made = app.database.state.assessments[SESSION]
    asked = (await quiz(app)).questions

    added = await add_summary(app)

    assert isinstance(added, ReadingSessionView)
    assert app.database.state.assessments[SESSION] == made
    assert made.findings == ()
    assert (await quiz(app)).questions == asked
    assert app.database.pending_assessments() == []
    assert len(app.assessor.assessed) == 1


@pytest.mark.requirement("SES-022")
@pytest.mark.parametrize("kind", ["basic", "inferential"])
async def test_after_an_answer_no_summary_is_added(app: App, kind: QuestionKind) -> None:
    _ = await assessment_of(app, summary=None, goals=COMPREHENSION)
    asked = next(
        each.question for each in (await quiz(app)).questions if each.question.kind == kind
    )
    answered = await app.reading.answer(READER, SESSION, asked.id, 0)

    refused = await add_summary(app)

    assert refused == Rejected("reading_session_not_awaiting_summary")
    assert await app.reading.get(READER, SESSION) == answered


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("SES-003")
async def test_a_repeated_later_summary_is_confirmed_after_an_answer(app: App) -> None:
    _ = await assessment_of(app, summary=None)
    _ = await add_summary(app)
    await answer_all(app, "right")

    repeated = await add_summary(app)

    assert repeated == await app.reading.get(READER, SESSION)


@pytest.mark.requirement("SES-022")
async def test_a_reading_session_that_is_still_reading_takes_no_summary(app: App) -> None:
    book = await add_book(app)
    _ = await app.reading.start(READER, SESSION, book.id, START)

    refused = await add_summary(app)

    assert refused == Rejected("reading_session_not_awaiting_summary")


@pytest.mark.requirement("QUIZ-002")
async def test_an_inferential_question_is_answered_once(app: App) -> None:
    _ = await assessment_of(app, goals=COMPREHENSION)
    asked = (await quiz(app)).questions[-1].question

    first = await app.reading.answer(READER, SESSION, asked.id, 1)
    again = await app.reading.answer(READER, SESSION, asked.id, 1)
    other = await app.reading.answer(READER, SESSION, asked.id, 2)

    assert asked.kind == "inferential"
    assert first == again
    assert other == Rejected("question_answered")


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

    read_and_written = (Part("reading", 40), Part("summary", 15))
    assert (handed_in.score, handed_in.awaited) == (Score(read_and_written), True)
    assert (halfway.score, halfway.awaited, halfway.is_open) == (
        Score((*read_and_written, Part("right_answers", 1))),
        False,
        True,
    )
    # The wrong answer takes nothing away.
    assert (done.score, done.is_open) == (
        Score((*read_and_written, Part("right_answers", 2))),
        False,
    )
    assert (halfway.understanding, done.understanding) == (None, 67)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.requirement("SCORE-004")
async def test_twenty_minutes_a_summary_and_four_right_answers_earn_64_points(app: App) -> None:
    await read_session(app, text=LONG_PAGE, minutes=20, goals=("comprehension",))
    await complete_pages(app)
    _ = await app.assessment.assess_next()

    await answer_all(app, "right", "right", "right", "right", "wrong")
    found = (await quiz(app)).score

    assert found is not None
    assert found == Score(
        (
            Part("reading", 40),
            Part("summary", 15),
            Part("inferential_questions", 5),
            Part("right_answers", 4),
        )
    )
    assert found.points == 64


@pytest.mark.requirement("SCORE-002")
async def test_a_reading_session_without_photos_counts_its_timer_and_awaits_no_question(
    app: App,
) -> None:
    await read_session(app, text=None, minutes=40)
    await complete_pages(app)

    found = await quiz(app)

    score = Score((Part("reading", 60, limited=True), Part("summary", 15)))
    assert (found.score, found.awaited) == (score, False)


@pytest.mark.requirement("SCORE-002")
async def test_while_photos_can_still_come_the_time_waits_and_questions_are_awaited(
    app: App,
) -> None:
    await read_session(app, text=None, minutes=20)

    found = await quiz(app)

    assert (found.score, found.awaited) == (Score((Part("summary", 15),)), True)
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
