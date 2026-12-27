"""What a reader is shown of a handed-in reading session: its questions, time and score.

The reading time depends on how fast the reader read before, so it takes their history.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from itertools import batched

from dogear_application.ports import PendingAssessment, UnitOfWork
from dogear_derived.challenges import SessionRead
from dogear_derived.missing import missing_between_photos, missing_pages
from dogear_derived.reading import read_count
from dogear_derived.score import (
    MINUTE,
    MOST_READING_TIME_A_DAY,
    Done,
    Score,
    score,
    understanding,
    understanding_held,
)
from dogear_derived.speed import (
    MOST_READS,
    EarlierRead,
    ReadingTime,
    Speed,
    likely_time,
    measured_speed,
    passage_words,
    reading_speed,
    reading_time,
    speed_of,
)
from dogear_derived.streak import makes_streak_day
from dogear_domain.accounts import Account
from dogear_domain.assessment import Answer, Assessment, Finding, Question, findings_told
from dogear_domain.identifiers import BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import Completed, HandedInReadingSession, PageBreak, Scan
from dogear_domain.words import NamedWords


def missing_count(
    scans: Sequence[Scan], session: ReadingSessionId, breaks: Sequence[PageBreak]
) -> int:
    """How many pages of a passage are named as missing."""
    between = sum(gap.count for gap in missing_pages(scans, session, breaks))
    return between + len(missing_between_photos(scans, session, breaks))


@dataclass(frozen=True, slots=True)
class SessionFacts:
    """What is stored of one handed-in reading session, as far as its quiz needs it."""

    scans: Sequence[Scan]
    breaks: Sequence[PageBreak]
    assessment: Assessment | None
    answers: Sequence[Answer]
    pending: PendingAssessment | None
    # None where the reader was not asked for unknown words.
    named: NamedWords | None

    @property
    def untold(self) -> bool:
        """Until the device tells that the pages are complete, a photo can still come."""
        return self.pending is not None and self.pending.language is None


@dataclass(frozen=True, slots=True)
class ReaderHistory:
    """The handed-in reading sessions of one reader, for the length of one unit of work."""

    account: Account
    sessions: Sequence[HandedInReadingSession]
    languages: Mapping[BookId, Language]
    stated: Mapping[ReadingSessionId, int]
    # The reading sessions whose pages were loaded.
    loaded: dict[ReadingSessionId, EarlierRead] = field(default_factory=dict)
    facts: dict[ReadingSessionId, SessionFacts] = field(default_factory=dict)
    # The reading times that were judged.
    times: dict[ReadingSessionId, ReadingTime] = field(default_factory=dict)

    async def prepare(self, work: UnitOfWork, sessions: Iterable[HandedInReadingSession]) -> None:
        """Load what the quizzes of these reading sessions take, all together.

        That is their facts, those of the earlier ones of their days and of all of the days
        before, and the pages that tell the speed of each.
        """
        wanted = {
            each.id: each
            for session in sessions
            for each in (session, *self.earlier_that_day(session), *self.of_the_day_before(session))
        }
        await self.gather(work, wanted.values())
        telling = {
            each.id: each
            for session in wanted.values()
            for each in self.earlier_in_language(session)[:MOST_READS]
        }
        await self._load(work, list(telling.values()))

    async def gather(self, work: UnitOfWork, sessions: Iterable[HandedInReadingSession]) -> None:
        """Load the facts of those that are not held, all together."""
        wanted = [each.id for each in sessions if each.id not in self.facts]
        if not wanted:
            return
        scans: defaultdict[ReadingSessionId, list[Scan]] = defaultdict(list)
        for scan in await work.pages.of_sessions(wanted):
            scans[scan.session].append(scan)
        breaks = await work.page_breaks.of_sessions(wanted)
        assessments = await work.assessments.of_sessions(wanted)
        answers = await work.assessments.answers_of_sessions(wanted)
        pending = await work.assessments.pending_of_sessions(wanted)
        named = await work.unknown_words.of_sessions(wanted)
        for session in wanted:
            self.facts[session] = SessionFacts(
                scans=scans[session],
                breaks=breaks.get(session, ()),
                assessment=assessments.get(session),
                answers=answers.get(session, ()),
                pending=pending.get(session),
                named=named.get(session),
            )

    async def time_for(self, work: UnitOfWork, session: HandedInReadingSession) -> ReadingTime:
        """The reading time of a reading session whose facts were gathered."""
        if session.id not in self.times:
            facts = self.facts[session.id]
            self.times[session.id] = await time_of(work, self, session, facts, untold=facts.untold)
        return self.times[session.id]

    async def read_of(self, work: UnitOfWork, session: HandedInReadingSession) -> EarlierRead:
        """What a reading session tells of the speed. Its facts, once gathered, take no query."""
        await self._load(work, [session])
        return self.loaded[session.id]

    async def reads(
        self, work: UnitOfWork, sessions: Iterable[HandedInReadingSession]
    ) -> Sequence[SessionRead]:
        """What each of these reading sessions tells a challenge. Prepared ones take no query."""
        born = self.account.birth_date
        found: list[SessionRead] = []
        for session in sessions:
            time = await self.time_for(work, session)
            read = await self.read_of(work, session)
            facts = self.facts[session.id]
            understood = understanding_held(understanding(facts.assessment, facts.answers))
            found.append(
                SessionRead(
                    session=session.id,
                    book=session.book,
                    started_at=session.started_at,
                    day=session.day,
                    minutes=time.counted // MINUTE,
                    speed=measured_speed(read, born, understood=understood),
                )
            )
        return found

    def earlier_that_day(self, session: HandedInReadingSession) -> Sequence[HandedInReadingSession]:
        """Those of the same day that started first, so they use the limit of the day first."""
        if session.day is None:
            return ()
        start = (session.started_at, session.id)
        return sorted(
            (
                each
                for each in self.sessions
                if each.day == session.day and (each.started_at, each.id) < start
            ),
            key=lambda each: (each.started_at, each.id),
        )

    def of_the_day_before(
        self, session: HandedInReadingSession
    ) -> Sequence[HandedInReadingSession]:
        day = session.day
        if day is None:
            return ()
        return [
            each for each in self.sessions if each.day is not None and (day - each.day).days == 1
        ]

    async def minutes_before(self, work: UnitOfWork, session: HandedInReadingSession) -> int:
        """The full minutes read earlier that day, counted no further than the limit."""
        minutes = 0
        for each in self.earlier_that_day(session):
            if minutes >= MOST_READING_TIME_A_DAY // MINUTE:
                break
            minutes += (await self.time_for(work, each)).counted // MINUTE
        return minutes

    async def of_streak_days(
        self, work: UnitOfWork, sessions: Iterable[HandedInReadingSession]
    ) -> Sequence[HandedInReadingSession]:
        """Those that make their day a streak day, of reading sessions whose facts were gathered."""
        return [
            each for each in sessions if makes_streak_day((await self.time_for(work, each)).counted)
        ]

    async def can_continue_streak(self, work: UnitOfWork, session: HandedInReadingSession) -> bool:
        """Whether the day before is a streak day, and no earlier one made its own day one."""
        if await self.of_streak_days(work, self.earlier_that_day(session)):
            return False
        return bool(await self.of_streak_days(work, self.of_the_day_before(session)))

    def earlier_in_language(
        self, session: HandedInReadingSession
    ) -> Sequence[HandedInReadingSession]:
        """Those in the language of its book that stopped before it, the newest first."""
        language = self.languages[session.book]
        return sorted(
            (
                each
                for each in self.sessions
                if each.stopped_at < session.stopped_at and self.languages[each.book] == language
            ),
            key=lambda each: each.stopped_at,
            reverse=True,
        )

    async def speed_for(self, work: UnitOfWork, session: HandedInReadingSession) -> Speed:
        """The speed to judge this reading session by.

        The pages of earlier reading sessions are loaded newest first, until
        enough of them tell a speed.
        """
        language = self.languages[session.book]
        born = self.account.birth_date
        reads: list[EarlierRead] = []
        telling = 0
        for batch in batched(self.earlier_in_language(session), MOST_READS, strict=False):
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
        pages: dict[ReadingSessionId, tuple[Sequence[Scan], Sequence[PageBreak]]] = {
            each.id: (self.facts[each.id].scans, self.facts[each.id].breaks)
            for each in wanted
            if each.id in self.facts
        }
        rest = [each.id for each in wanted if each.id not in pages]
        if rest:
            scans = await work.pages.of_sessions(rest)
            breaks = await work.page_breaks.of_sessions(rest)
            for each in rest:
                own = [scan for scan in scans if scan.session == each]
                pages[each] = (own, breaks.get(each, ()))
        for session in wanted:
            own, checked = pages[session.id]
            count = read_count(own, session.id)
            missing = missing_count(own, session.id, checked)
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
    # None for a reading session without a day.
    score: Score | None
    understanding: int | None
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
    facts: SessionFacts,
    *,
    untold: bool,
) -> ReadingTime:
    """The reading time that counts, from the words on the pages that are read so far.

    While photos can still come, a page between two others may be one of them, so none counts as
    missing: the likely time then only grows, and so does the time that counts.
    """
    speed = await history.speed_for(work, session)
    likely = None
    if any(scan.pages for scan in facts.scans):
        count = read_count(facts.scans, session.id)
        missing = 0 if untold else missing_count(facts.scans, session.id, facts.breaks)
        likely = likely_time(count.words, count.pages, missing, speed)
    if likely is None and untold:
        # The words of the photos to come are not in yet, so the time can only grow.
        likely = timedelta(0)
    return reading_time(session, likely, speed, history.stated.get(session.id))


async def quiz_of(
    work: UnitOfWork, history: ReaderHistory, session: HandedInReadingSession
) -> QuizView:
    """The quiz of a reading session of this history."""
    await history.prepare(work, [session])
    facts = history.facts[session.id]
    assessment = facts.assessment
    scanned = any(scan.pages for scan in facts.scans)
    chosen = {answer.question: answer.option for answer in facts.answers}
    questions = () if assessment is None else assessment.questions
    time = await history.time_for(work, session)
    # A stated time depends on no photo, so it is told at once.
    told = None if facts.untold and session.id not in history.stated else time
    findings: Sequence[Finding] = ()
    if assessment is not None and all(each.id in chosen for each in questions):
        findings = findings_told(assessment)
    earned = None
    if session.day is not None:
        earned = score(
            Done(
                reading_time=time.counted,
                told=told is not None,
                minutes_before=await history.minutes_before(work, session),
                summary=isinstance(session, Completed),
                questions=questions,
                answers=facts.answers,
                can_continue_streak=await history.can_continue_streak(work, session),
                looked_for_words=facts.named is not None,
            )
        )
    return QuizView(
        questions=[QuestionState(each, chosen.get(each.id)) for each in questions],
        findings=findings,
        awaited=(scanned or facts.untold) and facts.pending is not None,
        score=earned,
        understanding=understanding(assessment, facts.answers),
        reading_time=told,
        counted_time=time.counted,
    )
