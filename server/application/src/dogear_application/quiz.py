"""What a reader is shown of a handed-in reading session: its questions, time and score.

The reading time depends on how fast the reader read before, so it takes their history.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import batched

from dogear_application.ports import UnitOfWork
from dogear_derived.missing import missing_between_photos, missing_pages
from dogear_derived.reading import read_count
from dogear_derived.score import Score, score, understanding
from dogear_derived.speed import (
    MOST_READS,
    EarlierRead,
    ReadingTime,
    Speed,
    likely_time,
    passage_words,
    reading_speed,
    reading_time,
    speed_of,
)
from dogear_derived.tiers import tier_of
from dogear_domain.accounts import Account
from dogear_domain.assessment import Finding, Question, findings_told
from dogear_domain.identifiers import BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import HandedInReadingSession, PageBreak, Scan


def missing_count(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak]
) -> int:
    """How many pages of a passage are named as missing."""
    between = sum(gap.count for gap in missing_pages(scans, session, breaks))
    return between + len(missing_between_photos(scans, session, breaks))


@dataclass(frozen=True, slots=True)
class ReaderHistory:
    """The handed-in reading sessions of one reader, for the length of one unit of work."""

    account: Account
    sessions: Sequence[HandedInReadingSession]
    languages: Mapping[BookId, Language]
    stated: Mapping[ReadingSessionId, int]
    # The reading sessions whose pages were loaded.
    loaded: dict[ReadingSessionId, EarlierRead] = field(default_factory=dict)

    async def speed_for(self, work: UnitOfWork, session: HandedInReadingSession) -> Speed:
        """The speed to judge this reading session by.

        The pages of earlier reading sessions are loaded newest first, until
        enough of them tell a speed.
        """
        language = self.languages[session.book]
        born = self.account.birth_date
        earlier = sorted(
            (
                each
                for each in self.sessions
                if each.stopped_at < session.stopped_at and self.languages[each.book] == language
            ),
            key=lambda each: each.stopped_at,
            reverse=True,
        )
        reads: list[EarlierRead] = []
        telling = 0
        for batch in batched(earlier, MOST_READS, strict=False):
            await self._load(work, batch)
            found = [self.loaded[each.id] for each in batch]
            reads.extend(found)
            telling += sum(speed_of(read, born) is not None for read in found)
            if telling >= MOST_READS:
                break
        return reading_speed(session, language, born, reads)

    async def _load(self, work: UnitOfWork, sessions: Sequence[HandedInReadingSession]) -> None:
        wanted = [each for each in sessions if each.id not in self.loaded]
        if not wanted:
            return
        ids = [each.id for each in wanted]
        scans = await work.pages.of_sessions(ids)
        breaks = await work.page_breaks.of_sessions(ids)
        for session in wanted:
            own = [scan for scan in scans if scan.session == session.id]
            count = read_count(own, session.id)
            missing = missing_count(own, session.id, breaks.get(session.id, ()))
            self.loaded[session.id] = EarlierRead(
                session,
                words=round(passage_words(count.words, count.pages, missing)),
                language=self.languages[session.book],
                stated=self.stated.get(session.id),
            )


async def history_of(work: UnitOfWork, reader: Account) -> ReaderHistory:
    sessions = await work.reading_sessions.handed_in(reader.id)
    stated = await work.reading_sessions.reading_times([each.id for each in sessions])
    return ReaderHistory(
        account=reader,
        sessions=sessions,
        languages={book.id: book.language for book in await work.books.list_all()},
        stated={each.session: each.minutes for each in stated},
    )


@dataclass(frozen=True, slots=True)
class QuestionState:
    question: Question
    # The option that the reader chose, if they have answered.
    chosen: int | None


@dataclass(frozen=True, slots=True)
class QuizView:
    """The questions on a handed-in reading session, its reading time and its score."""

    questions: Sequence[QuestionState]
    # What the summary got wrong or left out, once every question has its answer.
    findings: Sequence[Finding]
    # Whether questions can still come.
    awaited: bool
    score: Score
    # None while photos can still come and no time is stated, so it can still grow.
    reading_time: ReadingTime | None
    # The time that the score counts, also while it is not told.
    counted_time: timedelta

    @property
    def is_open(self) -> bool:
        """Whether a question waits for its answer."""
        return any(each.chosen is None for each in self.questions)


async def time_of(
    work: UnitOfWork,
    history: ReaderHistory,
    session: HandedInReadingSession,
    scans: Sequence[Scan],
    *,
    untold: bool,
) -> ReadingTime:
    """The reading time that counts, from the words on the pages that are read so far.

    While photos can still come, a page between two others may be one of them, so none counts as
    missing: the likely time then only grows, and the stars never go down.
    """
    speed = await history.speed_for(work, session)
    likely = None
    if any(scan.session == session.id and scan.pages for scan in scans):
        breaks = () if untold else await work.page_breaks.of_session(session.id)
        count = read_count(scans, session.id)
        missing = 0 if untold else missing_count(scans, session.id, breaks)
        likely = likely_time(count.words, count.pages, missing, speed)
    if likely is None and untold:
        # The words of the photos to come are not in yet, so the stars can only go up.
        likely = timedelta(0)
    return reading_time(session, likely, speed, history.stated.get(session.id))


async def quiz_of(
    work: UnitOfWork,
    history: ReaderHistory,
    session: HandedInReadingSession,
    scans: Sequence[Scan],
    today: date,
) -> QuizView:
    """The quiz of a reading session, with `scans` holding every scan of it."""
    assessment = await work.assessments.of_session(session.id)
    answers = await work.assessments.answers(session.id)
    scanned = any(scan.session == session.id and scan.pages for scan in scans)
    pending = await work.assessments.pending_of(session.id)
    # Until the device tells that the pages are complete, a photo can still come.
    untold = pending is not None and pending.language is None
    chosen = {answer.question: answer.option for answer in answers}
    questions = () if assessment is None else assessment.questions
    time = await time_of(work, history, session, scans, untold=untold)
    findings: Sequence[Finding] = ()
    if assessment is not None and all(each.id in chosen for each in questions):
        findings = findings_told(assessment)
    return QuizView(
        questions=[QuestionState(each, chosen.get(each.id)) for each in questions],
        findings=findings,
        awaited=(scanned or untold) and pending is not None,
        score=score(
            time.counted,
            tier_of(history.account, today),
            understanding(assessment, answers),
            photographed=scanned,
        ),
        # A stated time depends on no photo, so it is told at once.
        reading_time=None if untold and session.id not in history.stated else time,
        counted_time=time.counted,
    )
