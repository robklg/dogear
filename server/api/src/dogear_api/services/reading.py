"""Reading sessions, their summaries, questions and scores, and the challenges."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import assert_never, override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import ReadingService
from dogear_api.services.photos import decoded
from dogear_api.services.problems import NOT_FOUND, UNPROCESSABLE, ProblemCode, refused
from dogear_application.bookmarks import BookmarkUseCases, BookmarkView
from dogear_application.challenges import ChallengeUseCases, ChallengeView
from dogear_application.ports import AskedWord
from dogear_application.quiz import QuestionState, QuizView
from dogear_application.reading import ReadingSessionView, ReadingUseCases, Retake, Timed
from dogear_application.rewards import RewardUseCases
from dogear_application.statistics import FinishedBookView, SessionOverTime, StatisticsUseCases
from dogear_application.words import WordUseCases
from dogear_derived.reading import PagesOfPhoto
from dogear_derived.score import Score
from dogear_derived.speed import ReadingTime
from dogear_derived.statistics import DayRead, Statistic
from dogear_derived.streak import Streak
from dogear_derived.words import CollectionWord
from dogear_domain.accounts import Account
from dogear_domain.assessment import Finding
from dogear_domain.identifiers import (
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
    UnknownWordId,
)
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    CompletedWithoutSummary,
    GivenInterval,
    Page,
    Reading,
    ReadingSession,
    Scan,
    intervals_of,
)
from dogear_domain.rejection import Rejected
from dogear_domain.words import Way

type Answer = models.ReadingSession | HTTPResult[models.ReadingSession | models.Problem] | Response

# The largest number of the int32 format of the HTTP contract.
LAST_PAGE = 2**31 - 1
# The most minutes that the HTTP contract holds. A device with a wrong clock can send more.
MOST_MINUTES = 100_000_000


def session_model(view: ReadingSessionView) -> models.ReadingSession:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = state_model(view)
    if view.quiz is not None:
        add_quiz(model, view.quiz)
    add_word_questions(model, view)
    if view.words_read is not None:
        model.wordsRead = view.words_read
    if view.pages_read is not None:
        model.pagesRead = view.pages_read
    if view.last_page is not None:
        model.lastPage = view.last_page
    if view.photos_to_retake:
        model.photosToRetake = [
            models.PhotoToRetake(scanId=photo.scan, reason=photo.reason)
            for photo in view.photos_to_retake
        ]
    if view.photos_not_used:
        model.photosNotUsed = list(view.photos_not_used)
    if view.photo_pages:
        model.photoPages = [photo_pages_model(photo) for photo in view.photo_pages]
    if view.missing_pages:
        model.missingPages = [
            models.MissingPages(after=gap.after, before=gap.before, count=gap.count)
            for gap in view.missing_pages
        ]
    if view.missing_between:
        model.missingBetweenPhotos = [
            models.MissingBetweenPhotos(afterScanId=place.after, beforeScanId=place.before)
            for place in view.missing_between
        ]
    return model


def photo_pages_model(photo: PagesOfPhoto) -> models.PhotoPages:
    pages: list[models.PhotoPage] = []
    for page in photo.pages:
        model = models.PhotoPage(given=page.is_given)
        if page.number is not None:
            model.number = page.number
        if page.reason is not None:
            model.reason = page.reason
        pages.append(model)
    return models.PhotoPages(scanId=photo.scan, pages=pages)


def score_model(score: Score | None, understood: int | None) -> models.Score:
    """The score for an earlier version of the app, which refuses one below 1."""
    model = models.Score(unit="points", amount=max(1, 0 if score is None else score.points))
    if understood is not None:
        model.understanding = understood
    return model


def earned_model(score: Score) -> models.EarnedScore:
    parts: list[models.ScorePart] = []
    for part in score.parts:
        model = models.ScorePart(key=part.key, points=part.points)
        if part.limited:
            model.limited = True
        parts.append(model)
    return models.EarnedScore(points=score.points, parts=parts)


def question_model(state: QuestionState) -> models.Question:
    question = state.question
    model = models.Question(
        id=question.id,
        text=question.text,
        options=[models.Option(root=option) for option in question.options],
        rightOption=question.right,
        quote=question.quote,
    )
    if question.page is not None:
        model.page = question.page
    if state.chosen is not None:
        model.chosenOption = state.chosen
    return model


def finding_model(finding: Finding) -> models.SummaryFinding:
    """A finding that is told, so its quote is in the passage."""
    model = models.SummaryFinding(kind=finding.kind, text=finding.text, quote=finding.passage_quote)
    if finding.summary_quote:
        model.summaryQuote = finding.summary_quote
    if finding.page is not None:
        model.page = finding.page
    return model


def time_model(time: ReadingTime) -> models.ReadingTime:
    return models.ReadingTime(minutes=time.counted // timedelta(minutes=1), asked=time.asked)


def word_question_model(
    state: QuestionState,
    words: Mapping[UnknownWordId, AskedWord],
    session: ReadingSessionId | None,
) -> models.WordQuestion:
    """A word question, with what is stored about its word.

    `session` is the reading session that asks, or None for a challenge. A word that is no
    longer stored went with its book, and was one of an earlier reading session.
    """
    question = state.question
    asked = None if question.word is None else words.get(question.word)
    model = models.WordQuestion(
        id=question.id,
        text=question.text,
        options=[models.Option(root=option) for option in question.options],
        rightOption=question.right,
        quote=question.quote,
        askedAgain=asked is None or asked.session != session,
    )
    if question.page is not None:
        model.page = question.page
    if state.chosen is not None:
        model.chosenOption = state.chosen
    if asked is not None:
        model.word = asked.text
        model.bookId = asked.book
        if asked.explanation is not None:
            model.explanation = asked.explanation
    return model


def add_word_questions(model: models.ReadingSession, view: ReadingSessionView) -> None:
    if view.quiz is None:
        return
    words = [state for state in view.quiz.questions if state.question.kind == "word"]
    if words:
        model.wordQuestions = [
            word_question_model(state, view.words, view.session.id) for state in words
        ]


def given_words(words: list[models.NamedWord] | None) -> list[tuple[str, Way]] | None:
    return None if words is None else [(word.text, word.way) for word in words]


def unknown_word_model(word: CollectionWord) -> models.UnknownWord:
    model = models.UnknownWord(
        id=word.id,
        text=word.text,
        language=word.language,
        bookId=word.book,
        learned=word.learned,
    )
    if word.explanation is not None:
        model.explanation = word.explanation
    if word.quote is not None:
        model.quote = word.quote
    if word.page is not None:
        model.page = word.page
    return model


def add_quiz(model: models.ReadingSession, quiz: QuizView) -> None:
    model.score = score_model(quiz.score, quiz.understanding)
    if quiz.score is not None:
        model.earned = earned_model(quiz.score)
    model.questionsAwaited = quiz.awaited
    if quiz.reading_time is not None:
        model.readingTime = time_model(quiz.reading_time)
    basic = [state for state in quiz.questions if state.question.kind == "basic"]
    if basic:
        model.questions = [question_model(state) for state in basic]
    inferential = [state for state in quiz.questions if state.question.kind == "inferential"]
    if inferential:
        model.inferentialQuestions = [question_model(state) for state in inferential]
    if quiz.findings:
        model.summaryFindings = [finding_model(finding) for finding in quiz.findings]


def bookmark_model(view: BookmarkView) -> models.Bookmark:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    model = models.Bookmark(
        bookId=view.session.book,
        readingSessionId=view.session.id,
        startedAt=view.session.started_at,
        stoppedAt=view.session.stopped_at,
        hasStory=view.has_story,
        score=score_model(view.quiz.score, view.quiz.understanding),
        openQuestions=view.quiz.is_open or view.quiz.awaited,
    )
    if view.quiz.score is not None:
        model.earned = earned_model(view.quiz.score)
    if view.last_page is not None:
        model.lastPage = view.last_page
    if view.words_read is not None:
        model.wordsRead = view.words_read
    if view.quiz.reading_time is not None:
        model.readingTime = time_model(view.quiz.reading_time)
    if view.timer_minutes is not None:
        model.timerMinutes = min(view.timer_minutes, MOST_MINUTES)
    return model


def statistic_models(statistics: Sequence[Statistic]) -> list[models.Statistic]:
    return [models.Statistic(key=each.key, value=each.value) for each in statistics]


def statistics_model(statistics: Sequence[Statistic]) -> models.StatisticList:
    return models.StatisticList(statistics=statistic_models(statistics))


def finished_book_model(view: FinishedBookView) -> models.FinishedBook:
    return models.FinishedBook(
        bookId=view.book,
        finishedAt=view.finished_at,
        statistics=statistic_models(view.statistics),
    )


def day_read_model(found: DayRead) -> models.DayRead:
    return models.DayRead(day=found.day, minutes=min(found.minutes, MOST_MINUTES))


def streak_model(streak: Streak) -> models.Streak:
    return models.Streak(days=streak.days, lastDay=streak.last_day)


def session_statistics_model(found: SessionOverTime) -> models.ReadingSessionStatistics:
    return models.ReadingSessionStatistics(
        bookId=found.book,
        day=found.day,
        language=found.language,
        startsBook=found.starts_book,
        statistics=statistic_models(found.statistics),
    )


def scanned_page(page: Page) -> dict[str, int | str]:
    """A page as answered: a number and an orientation other than upright, where it has them."""
    answered: dict[str, int | str] = {"words": page.words}
    if page.number is not None:
        answered["number"] = page.number
    if page.orientation not in (None, "top"):
        answered["orientation"] = page.orientation
    return answered


def scan_model(scan: Scan) -> models.Scan:
    return models.Scan.model_validate({"pages": [scanned_page(page) for page in scan.pages]})


def state_model(view: ReadingSessionView) -> models.ReadingSession:
    """What a reading session holds by its state, and the goals of its start."""
    model = bare_state_model(view.session)
    if view.session.goals:
        model.goals = list(view.session.goals)
    return model


def interval_models(session: ReadingSession) -> list[models.ReadingInterval]:
    """The reading intervals in order, the running one last and without a stop."""
    found = [
        models.ReadingInterval(startedAt=each.started_at, stoppedAt=each.stopped_at)
        for each in intervals_of(session)
    ]
    if isinstance(session, Reading):
        started_at = session.pauses[-1].resumed_at if session.pauses else session.started_at
        # A stop that is not given is left out of the answer.
        found.append(models.ReadingInterval(startedAt=started_at))
    return found


def given_intervals(intervals: list[models.ReadingInterval]) -> list[GivenInterval]:
    return [GivenInterval(each.startedAt, each.stoppedAt) for each in intervals]


def handed_in(
    session: UUID, intervals: list[models.ReadingInterval] | None
) -> ReadingSessionId | Timed:
    identifier = ReadingSessionId(session)
    return identifier if intervals is None else Timed(identifier, given_intervals(intervals))


def holds_null(body: models.Timer | models.NewSummary | models.Completion) -> bool:
    """Whether a field of the reading intervals is null, which the HTTP contract does not allow."""
    if "intervals" in body.model_fields_set and body.intervals is None:
        return True
    return any(
        "stoppedAt" in each.model_fields_set and each.stoppedAt is None
        for each in body.intervals or ()
    )


def bare_state_model(session: ReadingSession) -> models.ReadingSession:
    model = bounds_model(session)
    if session.pauses:
        model.intervals = interval_models(session)
    return model


def bounds_model(session: ReadingSession) -> models.ReadingSession:
    """What a reading session holds by its state, from its first start to its last stop."""
    match session:
        case Reading():
            return models.ReadingSession(
                id=session.id, bookId=session.book, state="reading", startedAt=session.started_at
            )
        case AwaitingSummary():
            return models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="awaiting_summary",
                startedAt=session.started_at,
                stoppedAt=session.stopped_at,
            )
        case CompletedWithoutSummary():
            return models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="completed",
                startedAt=session.started_at,
                stoppedAt=session.stopped_at,
            )
        case Completed():
            summary = models.Summary(
                text=session.summary.text, writtenAt=session.summary.written_at
            )
            return models.ReadingSession(
                id=session.id,
                bookId=session.book,
                state="completed",
                startedAt=session.started_at,
                stoppedAt=session.stopped_at,
                summary=summary,
            )
        case _:
            assert_never(session)


def challenge_model(view: ChallengeView) -> models.Challenge:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    offer = view.offer
    model = models.Challenge(
        id=offer.id,
        kind=offer.kind,
        state=view.state,
        points=view.points,
        target=offer.target,
        lastDay=view.last_day,
    )
    if offer.usual is not None:
        model.usual = offer.usual
    if offer.book is not None:
        model.bookId = offer.book
    if view.progress is not None:
        model.progress = view.progress
    if view.questions:
        model.questions = [word_question_model(state, view.words, None) for state in view.questions]
    return model


def challenge_of_day(view: ChallengeView | None) -> models.ChallengeOfDay:
    model = models.ChallengeOfDay()
    if view is not None:
        model.challenge = challenge_model(view)
    return model


def answer(result: ReadingSessionView | Rejected[ProblemCode]) -> Answer:
    if isinstance(result, Rejected):
        return refused(result.code)
    return session_model(result)


@dataclass(frozen=True, slots=True)
class ReadingSessions(ReadingService[Account]):
    use_cases: ReadingUseCases
    bookmarks: BookmarkUseCases
    statistics: StatisticsUseCases
    rewards: RewardUseCases
    words: WordUseCases
    challenges: ChallengeUseCases

    @override
    async def ask_challenge(
        self, *, principal: Account, body: models.ChallengeDay
    ) -> models.ChallengeOfDay:
        return challenge_of_day(await self.challenges.of_day(principal, body.day))

    @override
    async def answer_challenge(
        self, *, principal: Account, challengeId: UUID, body: models.ChallengeAnswer
    ) -> models.ChallengeOfDay | HTTPResult[models.ChallengeOfDay | models.Problem]:
        found = await self.challenges.answer(
            principal, ChallengeId(challengeId), body.choice, body.answeredAt
        )
        if isinstance(found, Rejected):
            return refused(found.code)
        return challenge_of_day(found)

    @override
    async def answer_challenge_question(
        self, *, principal: Account, challengeId: UUID, questionId: UUID, body: models.Answer
    ) -> models.ChallengeOfDay | HTTPResult[models.ChallengeOfDay | models.Problem]:
        found = await self.challenges.answer_question(
            principal, ChallengeId(challengeId), QuestionId(questionId), body.option
        )
        if isinstance(found, Rejected):
            return refused(found.code)
        return challenge_of_day(found)

    @override
    async def suggest_words(
        self, *, principal: Account, readingSessionId: UUID
    ) -> models.WordSuggestions | HTTPResult[models.WordSuggestions | models.Problem] | Response:
        found = await self.words.suggestions(principal.id, ReadingSessionId(readingSessionId))
        if isinstance(found, Rejected):
            return refused(found.code)
        return models.WordSuggestions(
            underlined=list(found.underlined), suggested=list(found.suggested)
        )

    @override
    async def list_unknown_words(
        self, *, principal: Account, page: int | None
    ) -> models.UnknownWordPage | HTTPResult[models.UnknownWordPage | models.Problem]:
        # The server code checks the lower bound of the contract, and not that of its int32.
        if page is not None and page > LAST_PAGE:
            return HTTPResult(UNPROCESSABLE, models.Problem(code="request_malformed"))
        found = await self.words.collection(principal.id, page or 1)
        return models.UnknownWordPage(
            words=[unknown_word_model(word) for word in found.words],
            total=found.total,
            learned=found.learned,
        )

    @override
    async def get_balance(self, *, principal: Account) -> models.Balance:
        standing = await self.rewards.standing(principal)
        model = models.Balance(points=standing.balance)
        if standing.streak is not None:
            model.streak = streak_model(standing.streak)
        return model

    @override
    async def get_book_progress(
        self, *, principal: Account, bookId: UUID
    ) -> models.StatisticList | HTTPResult[models.StatisticList | models.Problem] | Response:
        found = await self.statistics.book_progress(principal, BookId(bookId))
        if isinstance(found, Rejected):
            # The book is what the URL names, so the refusal is not one of the content.
            return HTTPResult(NOT_FOUND, models.Problem(code=found.code))
        return statistics_model(found)

    @override
    async def list_bookmarks(self, *, principal: Account) -> models.BookmarkList:
        found = await self.bookmarks.of_reader(principal.id)
        return models.BookmarkList(bookmarks=[bookmark_model(each) for each in found])

    @override
    async def list_finished_books(self, *, principal: Account) -> models.FinishedBookList:
        found = await self.statistics.finished_books(principal)
        return models.FinishedBookList(finishedBooks=[finished_book_model(each) for each in found])

    @override
    async def get_statistics(self, *, principal: Account) -> models.StatisticsOverTime:
        found = await self.statistics.over_time(principal)
        return models.StatisticsOverTime(
            readingSessions=[session_statistics_model(each) for each in found]
        )

    @override
    async def list_days_read(self, *, principal: Account) -> models.DayReadList:
        found = await self.statistics.days_over_time(principal)
        return models.DayReadList(days=[day_read_model(each) for each in found])

    @override
    async def record_timer(
        self, *, principal: Account, readingSessionId: UUID, body: models.Timer
    ) -> Answer:
        if holds_null(body):
            return refused("request_malformed")
        return answer(
            await self.use_cases.record_timer(
                principal.id,
                ReadingSessionId(readingSessionId),
                given_intervals(body.intervals),
            )
        )

    @override
    async def tell_again(
        self, *, principal: Account, readingSessionId: UUID, language: str
    ) -> models.Retelling | HTTPResult[models.Retelling | models.Problem] | Response:
        told = await self.bookmarks.retelling(
            principal.id, ReadingSessionId(readingSessionId), language
        )
        if isinstance(told, Rejected):
            return refused(told.code)
        if told is None:
            return models.Retelling(language=language)
        return models.Retelling(language=language, text=told.text)

    @override
    async def request_assessment(
        self, *, principal: Account, readingSessionId: UUID, body: models.AssessmentRequest
    ) -> HTTPResult[models.Problem] | Response | None:
        requested = await self.use_cases.pages_complete(
            principal.id, ReadingSessionId(readingSessionId), body.language
        )
        if isinstance(requested, Rejected):
            return refused(requested.code)
        return None

    @override
    async def answer_question(
        self, *, principal: Account, readingSessionId: UUID, questionId: UUID, body: models.Answer
    ) -> Answer:
        return answer(
            await self.use_cases.answer(
                principal.id,
                ReadingSessionId(readingSessionId),
                QuestionId(questionId),
                body.option,
            )
        )

    @override
    async def state_reading_time(
        self, *, principal: Account, readingSessionId: UUID, body: models.StatedReadingTime
    ) -> Answer:
        return answer(
            await self.use_cases.state_reading_time(
                principal.id, ReadingSessionId(readingSessionId), body.minutes
            )
        )

    @override
    async def start_reading_session(
        self, *, principal: Account, readingSessionId: UUID, body: models.ReadingStart
    ) -> Answer:
        # The generated model reads a null as a field that is left out, and the
        # HTTP contract allows none.
        if "goals" in body.model_fields_set and body.goals is None:
            return refused("request_malformed")
        return answer(
            await self.use_cases.start(
                principal.id,
                ReadingSessionId(readingSessionId),
                BookId(body.bookId),
                body.startedAt,
                [skill.root for skill in body.goals or ()],
            )
        )

    @override
    async def get_reading_session(self, *, principal: Account, readingSessionId: UUID) -> Answer:
        return answer(await self.use_cases.get(principal.id, ReadingSessionId(readingSessionId)))

    @override
    async def list_unfinished_reading_sessions(
        self, *, principal: Account
    ) -> models.ReadingSessionList:
        views = await self.use_cases.unfinished(principal.id)
        return models.ReadingSessionList(readingSessions=[session_model(view) for view in views])

    @override
    async def discard_reading_session(
        self, *, principal: Account, readingSessionId: UUID
    ) -> HTTPResult[models.Problem] | Response | None:
        discarded = await self.use_cases.discard(principal.id, ReadingSessionId(readingSessionId))
        if isinstance(discarded, Rejected):
            return refused(discarded.code)
        return None

    @override
    async def stop_reading(
        self, *, principal: Account, readingSessionId: UUID, body: models.ReadingStop
    ) -> Answer:
        return answer(
            await self.use_cases.stop(
                principal.id, ReadingSessionId(readingSessionId), body.stoppedAt
            )
        )

    @override
    async def complete_without_summary(
        self, *, principal: Account, readingSessionId: UUID, body: models.Completion
    ) -> Answer:
        if "unknownWords" in body.model_fields_set and body.unknownWords is None:
            return refused("request_malformed")
        if holds_null(body):
            return refused("request_malformed")
        return answer(
            await self.use_cases.complete_without_summary(
                principal.id,
                handed_in(readingSessionId, body.intervals),
                body.completedAt,
                given_words(body.unknownWords),
            )
        )

    @override
    async def scan_pages(
        self, *, principal: Account, readingSessionId: UUID, scanId: UUID, body: models.PagePhoto
    ) -> models.Scan | HTTPResult[models.Scan | models.Problem] | Response:
        content = decoded(body.photo, body.mediaType)
        if content is None:
            return refused("page_photo_malformed")
        scan_id = ScanId(scanId)
        scan = await self.use_cases.scan(
            principal.id,
            ReadingSessionId(readingSessionId),
            scan_id if body.retakeOf is None else Retake(scan_id, of=ScanId(body.retakeOf)),
            content,
            body.takenAt,
        )
        if isinstance(scan, Rejected):
            return refused(scan.code)
        return scan_model(scan)

    @override
    async def remove_scan(
        self, *, principal: Account, readingSessionId: UUID, scanId: UUID
    ) -> HTTPResult[models.Problem] | Response | None:
        removed = await self.use_cases.remove_scan(
            principal.id, ReadingSessionId(readingSessionId), ScanId(scanId)
        )
        if isinstance(removed, Rejected):
            return refused(removed.code)
        return None

    @override
    async def finish_book(
        self, *, principal: Account, bookId: UUID, body: models.BookFinished
    ) -> HTTPResult[models.Problem] | Response | None:
        finished = await self.use_cases.finish_book(principal.id, BookId(bookId), body.finishedAt)
        if isinstance(finished, Rejected):
            return refused(finished.code)
        return None

    @override
    async def submit_summary(
        self, *, principal: Account, readingSessionId: UUID, body: models.NewSummary
    ) -> Answer:
        if "unknownWords" in body.model_fields_set and body.unknownWords is None:
            return refused("request_malformed")
        if holds_null(body):
            return refused("request_malformed")
        return answer(
            await self.use_cases.submit_summary(
                principal.id,
                handed_in(readingSessionId, body.intervals),
                body.text,
                body.writtenAt,
                given_words(body.unknownWords),
            )
        )
