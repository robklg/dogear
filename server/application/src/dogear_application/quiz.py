"""What a reader is shown of a handed-in reading session: its questions, time and score.

The reading time depends on how fast the reader read before, so it takes their history.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import batched

from dogear_application.ports import PendingAssessment, UnitOfWork
from dogear_derived.challenges import IntervalRead, SessionRead
from dogear_derived.missing import missing_between_photos, missing_pages
from dogear_derived.reading import read_count, time_of_days, time_of_intervals, timer_time
from dogear_derived.score import (
    MINUTE,
    MOST_READING_TIME_A_DAY,
    DayDone,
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
from dogear_derived.streak import brings_to_streak_day, makes_streak_day
from dogear_domain.accounts import Account, ReaderRejection
from dogear_domain.assessment import Answer, Assessment, Finding, Question, findings_told
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import (
    AwaitingSummary,
    Completed,
    HandedInReadingSession,
    PageBreak,
    Reading,
    ReadingSession,
    Scan,
    UnfinishedReadingSession,
    intervals_of,
)
from dogear_domain.rejection import Rejected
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


def days_of(session: ReadingSession) -> frozenset[date]:
    """The days of the reading intervals that ended, of a reading session with a day."""
    if session.day is None:
        return frozenset()
    return frozenset(each.day for each in intervals_of(session) if each.day is not None)


def by_day[Session: ReadingSession](
    sessions: Sequence[Session],
) -> Mapping[date, Sequence[Session]]:
    found: defaultdict[date, list[Session]] = defaultdict(list)
    for session in sessions:
        for day in days_of(session):
            found[day].append(session)
    return found


def place_on(day: date, session: ReadingSession) -> tuple[datetime, ReadingSessionId]:
    """What orders the reading sessions of a day: the first start on it, then the identifier."""
    starts = [each.started_at for each in intervals_of(session) if each.day == day]
    return min(starts), session.id


@dataclass(frozen=True, slots=True)
class ReaderHistory:
    """The reading sessions of one reader, for the length of one unit of work."""

    account: Account
    # The handed-in ones.
    sessions: Sequence[HandedInReadingSession]
    # Those not handed in count for the streak and the days read only.
    unfinished: Sequence[UnfinishedReadingSession]
    languages: Mapping[BookId, Language]
    stated: Mapping[ReadingSessionId, int]
    handed_in_on: Mapping[date, Sequence[HandedInReadingSession]]
    unfinished_on: Mapping[date, Sequence[UnfinishedReadingSession]]
    # The reading sessions whose pages were loaded.
    loaded: dict[ReadingSessionId, EarlierRead] = field(default_factory=dict)
    facts: dict[ReadingSessionId, SessionFacts] = field(default_factory=dict)
    # The reading times that were judged.
    times: dict[ReadingSessionId, ReadingTime] = field(default_factory=dict)

    async def prepare(self, work: UnitOfWork, sessions: Iterable[HandedInReadingSession]) -> None:
        """Load what the quizzes of these reading sessions take, all together.

        That is their facts, those of all of their days and of the days before, and the pages
        that tell the speed of each.
        """
        wanted = {each.id: each for each in sessions}
        days = {day for each in wanted.values() for day in days_of(each)}
        near = days | {day - timedelta(days=1) for day in days if day > date.min}
        wanted |= {each.id: each for day in near for each in self.handed_in_on.get(day, ())}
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
                    intervals=tuple(
                        IntervalRead(interval.started_at, interval.day, part)
                        for interval, part in time_of_intervals(session, time.counted)
                    ),
                    speed=measured_speed(read, born, understood=understood),
                )
            )
        return found

    def earlier_on(
        self, day: date, session: HandedInReadingSession
    ) -> Sequence[HandedInReadingSession]:
        """Those handed in that started before it on that day, the first one first."""
        place = place_on(day, session)
        return sorted(
            (each for each in self.handed_in_on.get(day, ()) if place_on(day, each) < place),
            key=lambda each: place_on(day, each),
        )

    async def time_on(self, work: UnitOfWork, session: HandedInReadingSession, day: date) -> int:
        """The full minutes of the reading time that counts on that day."""
        time = await self.time_for(work, session)
        return time_of_days(session, time.counted)[day] // MINUTE

    async def minutes_before(
        self, work: UnitOfWork, session: HandedInReadingSession, day: date
    ) -> int:
        """The full minutes read earlier that day, counted no further than the limit."""
        minutes = 0
        for each in self.earlier_on(day, session):
            if minutes >= MOST_READING_TIME_A_DAY // MINUTE:
                break
            minutes += await self.time_on(work, each, day)
        return minutes

    def is_told(self, session: HandedInReadingSession) -> bool:
        """Whether its reading time is told. The facts of the reading session were gathered.

        A stated time depends on no photo, so it is told at once.
        """
        return not self.facts[session.id].untold or session.id in self.stated

    async def streak_time(self, work: UnitOfWork, session: ReadingSession) -> timedelta:
        """The reading time for a streak day and the days read (SES-020).

        That is the timer until the reading time is told. The facts of a handed-in reading
        session were gathered.
        """
        if isinstance(session, Reading | AwaitingSummary) or not self.is_told(session):
            return timer_time(session)
        return (await self.time_for(work, session)).counted

    async def streak_time_on(
        self, work: UnitOfWork, sessions: Iterable[ReadingSession], day: date
    ) -> timedelta:
        total = timedelta(0)
        for each in sessions:
            total += time_of_days(each, await self.streak_time(work, each))[day]
        return total

    async def is_streak_day(self, work: UnitOfWork, day: date) -> bool:
        sessions = (*self.handed_in_on.get(day, ()), *self.unfinished_on.get(day, ()))
        return makes_streak_day(await self.streak_time_on(work, sessions, day))

    async def streak_days(self, work: UnitOfWork) -> Sequence[date]:
        """Every streak day of the reader, once the facts of all reading sessions are gathered."""
        days = sorted(self.handed_in_on.keys() | self.unfinished_on.keys())
        return [day for day in days if await self.is_streak_day(work, day)]

    async def earns_streak(
        self, work: UnitOfWork, session: HandedInReadingSession, day: date, own: timedelta
    ) -> bool:
        """Whether it brings the day to a streak day, after a streak day (SCORE-007)."""
        if day == date.min or not await self.is_streak_day(work, day - timedelta(days=1)):
            return False
        # One whose time is not told earns no extra yet, so it takes it from no other (SCORE-005).
        earlier = [each for each in self.earlier_on(day, session) if self.is_told(each)]
        before = await self.streak_time_on(work, earlier, day)
        return brings_to_streak_day(before, own)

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


async def reader_asked_about(
    work: UnitOfWork, principal: Account, account_id: AccountId
) -> Account | Rejected[ReaderRejection]:
    """The reader whose reading the principal is told (ACC-012)."""
    # Before any lookup, so a reader learns nothing about which accounts exist.
    if principal.role != "parent":
        return Rejected("not_a_parent")
    account = await work.accounts.account(account_id)
    if account is None:
        return Rejected("account_not_found")
    if account.role != "reader":
        return Rejected("account_not_a_reader")
    return account


async def history_of(work: UnitOfWork, reader: Account) -> ReaderHistory:
    sessions = await work.reading_sessions.handed_in(reader.id)
    unfinished = await work.reading_sessions.unfinished(reader.id)
    stated = await work.reading_sessions.reading_times([each.id for each in sessions])
    return ReaderHistory(
        account=reader,
        sessions=sessions,
        unfinished=unfinished,
        languages={book.id: book.language for book in await work.books.list_all()},
        stated={each.session: each.minutes for each in stated},
        handed_in_on=by_day(sessions),
        unfinished_on=by_day(unfinished),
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
    told = time if history.is_told(session) else None
    findings: Sequence[Finding] = ()
    if assessment is not None and all(each.id in chosen for each in questions):
        findings = findings_told(assessment)
    earned = None
    if session.day is not None:
        parts = time_of_days(session, time.counted)
        days = [
            DayDone(
                await history.minutes_before(work, session, day),
                parts[day],
                told is not None and await history.earns_streak(work, session, day, parts[day]),
            )
            for day in sorted(days_of(session))
        ]
        earned = score(
            Done(
                days=days,
                told=told is not None,
                summary=isinstance(session, Completed),
                questions=questions,
                answers=facts.answers,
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
