"""The challenges: when one is due, which one, what it asks, and whether it is met.

The one place for the numbers of the rules and for the list of challenges. A
challenge is added with its kind in the domain, its entry in `CHALLENGES` here
and its texts in the browser app.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from hashlib import sha256
from itertools import accumulate
from math import ceil
from statistics import median
from typing import Literal

from dogear_domain.assessment import Answer, Question
from dogear_domain.challenges import (
    ChallengeAnswer,
    ChallengeKind,
    ChallengeOffer,
    acceptance,
    final_answer,
)
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    ReadingSessionId,
    UnknownWordId,
)
from dogear_domain.skills import Skill

# How often: at least this long between two offers, and then one day in this many.
DAYS_BETWEEN_OFFERS = 7
ONE_IN = 3
# How long after its first reading session with a day a reader gets the first offer.
DAYS_READ_BEFORE_THE_FIRST = 7
DAYS_OFFERED = 7
DAYS_OF_A_RUN = 7
# How long after its last day a met challenge is still told.
DAYS_MET_IS_TOLD = 7

# The reading speed: the step above the usual one in percent, and its bounds.
CLEAR_STEP = 15
FASTEST_ASKED = 300
SPEEDS_OF_THE_USUAL = 10
FEWEST_SPEEDS = 3

# The reading time: the usual week of those with reading among the weeks before,
# the step above it in percent, and its bounds in minutes.
WEEKS_BEFORE = 4
DAYS_OF_A_WEEK = 7
MORE_TIME = 25
ROUNDED_TO = 5
LEAST_MINUTES = 30
MOST_MINUTES = 210

# The check of earlier words.
WORDS_ASKED = 5
RIGHT_TO_MEET = 4

type State = Literal["offered", "accepted", "met"]
type Purpose = Literal["due", "kind"]


@dataclass(frozen=True, slots=True)
class IntervalRead:
    """One reading interval, with its part of the reading time that counts."""

    started_at: datetime
    day: date | None
    time: timedelta


@dataclass(frozen=True, slots=True)
class SessionRead:
    """What one handed-in reading session tells a challenge."""

    session: ReadingSessionId
    book: BookId
    started_at: datetime
    day: date | None
    intervals: Sequence[IntervalRead]
    # The words a minute that show as progress (STAT-001), or none.
    speed: int | None


def minutes_by_day(read: SessionRead) -> Mapping[date, int]:
    """The full minutes of one reading session on each of its days."""
    times: defaultdict[date, timedelta] = defaultdict(timedelta)
    for interval in read.intervals:
        if interval.day is not None:
            times[interval.day] += interval.time
    return {day: time // timedelta(minutes=1) for day, time in times.items()}


@dataclass(frozen=True, slots=True)
class SoFar:
    """What the numbers of a challenge come from, on the day of an offer."""

    day: date
    reads: Sequence[SessionRead]
    # The book that the reader is in: that of the last handed-in reading session, where it
    # belongs to the reader.
    book: BookId | None
    # The reading sessions of that book since it was last finished. None once it is finished.
    since_finish: AbstractSet[ReadingSessionId]
    # The words of a check, or none where there are too few.
    words: Sequence[UnknownWordId]


@dataclass(frozen=True, slots=True)
class Numbers:
    """What an offer asks, and what it names beside it."""

    target: int
    usual: int | None = None
    book: BookId | None = None
    words: Sequence[UnknownWordId] = ()


@dataclass(frozen=True, slots=True)
class Answered:
    """One answered question of a challenge."""

    # The date of the answer in UTC.
    day: date
    right: bool


@dataclass(frozen=True, slots=True)
class Attempt:
    """A challenge with what the reader did with it."""

    offer: ChallengeOffer
    answers: Sequence[ChallengeAnswer]
    answered: Sequence[Answered] = ()


def answered_of(questions: Sequence[tuple[Question, Answer | None]]) -> Sequence[Answered]:
    return [
        Answered(answer.answered_at.date(), answer.option == question.right)
        for question, answer in questions
        if answer is not None
    ]


# How far a challenge is, and the day on which it reached its target, or else how far it is.
type Progress = tuple[int, date] | None


def speed_numbers(reading: SoFar) -> Numbers | None:
    speeds = [
        each.speed
        for each in sorted(reading.reads, key=lambda read: (read.started_at, read.session))
        if each.session in reading.since_finish and each.speed is not None
    ][-SPEEDS_OF_THE_USUAL:]
    if reading.book is None or len(speeds) < FEWEST_SPEEDS:
        return None
    usual = median(speeds)
    target = ceil(usual * (100 + CLEAR_STEP) / 100)
    if target > FASTEST_ASKED:
        return None
    return Numbers(target, round(usual), book=reading.book)


def speed_progress(
    offer: ChallengeOffer, reads: Sequence[SessionRead], _: Sequence[Answered]
) -> Progress:
    measured = [
        (each.speed, each.day)
        for each in reads
        if each.book == offer.book and each.speed is not None and each.day is not None
    ]
    if not measured:
        return None
    best = max(speed for speed, _day in measured)
    met = [day for speed, day in measured if speed >= offer.target]
    return best, min(met) if met else next(day for speed, day in measured if speed == best)


def week_numbers(reading: SoFar) -> Numbers | None:
    weeks: set[int] = set()
    total = 0
    for each in reading.reads:
        for day, minutes in minutes_by_day(each).items():
            before = (reading.day - day).days
            if minutes and 1 <= before <= WEEKS_BEFORE * DAYS_OF_A_WEEK:
                weeks.add((before - 1) // DAYS_OF_A_WEEK)
                total += minutes
    if not weeks:
        return None
    # In whole numbers, so no rounding of a fraction moves the target.
    steps = -(-total * (100 + MORE_TIME) // (100 * len(weeks) * ROUNDED_TO))
    target = max(LEAST_MINUTES, min(MOST_MINUTES, steps * ROUNDED_TO))
    if target * len(weeks) <= total:
        return None
    return Numbers(target, total // len(weeks))


def week_progress(
    offer: ChallengeOffer, reads: Sequence[SessionRead], _: Sequence[Answered]
) -> Progress:
    dated = sorted(item for each in reads for item in minutes_by_day(each).items())
    if not dated:
        return None
    sums = list(accumulate(minutes for _day, minutes in dated))
    reached = (day for (day, _), so_far in zip(dated, sums, strict=True) if so_far >= offer.target)
    return sums[-1], next(reached, dated[-1][0])


def word_numbers(reading: SoFar) -> Numbers | None:
    if len(reading.words) < WORDS_ASKED:
        return None
    return Numbers(RIGHT_TO_MEET, words=tuple(reading.words[:WORDS_ASKED]))


def word_progress(
    offer: ChallengeOffer, _: Sequence[SessionRead], answered: Sequence[Answered]
) -> Progress:
    if not answered:
        return None
    right = sorted(each.day for each in answered if each.right)
    if len(right) >= offer.target:
        return len(right), right[offer.target - 1]
    return len(right), max(each.day for each in answered)


@dataclass(frozen=True, slots=True)
class Entry:
    kind: ChallengeKind
    # None for a challenge of every reader.
    goal: Skill | None
    points: int
    # What an offer of this day asks, or None where the reading gives no numbers.
    numbers: Callable[[SoFar], Numbers | None]
    progress: Callable[[ChallengeOffer, Sequence[SessionRead], Sequence[Answered]], Progress]


CHALLENGES = (
    Entry("reading_speed", "reading_speed", 30, speed_numbers, speed_progress),
    Entry("weekly_reading_time", None, 40, week_numbers, week_progress),
    Entry("earlier_words", "vocabulary", 15, word_numbers, word_progress),
)


def entry_of(kind: ChallengeKind) -> Entry:
    return next(entry for entry in CHALLENGES if entry.kind == kind)


def draw(account: AccountId, day: date, purpose: Purpose) -> int:
    """A number for one account, day and purpose. The same arguments give the same one."""
    return int.from_bytes(sha256(f"{account}:{day.isoformat()}:{purpose}".encode()).digest())


def last_day(offer: ChallengeOffer, answers: Sequence[ChallengeAnswer]) -> date:
    """The last day of the run where the offer was accepted, else that of the offer."""
    accepted = acceptance(answers)
    if accepted is None:
        return offer.offered_on + timedelta(days=DAYS_OFFERED - 1)
    return accepted.day + timedelta(days=DAYS_OF_A_RUN - 1)


def may_be_due(
    account: AccountId,
    day: date,
    last_offer: ChallengeOffer | None,
    last_answers: Sequence[ChallengeAnswer],
) -> bool:
    """Whether a challenge is due, as far as that can be told without the reading of the reader."""
    if draw(account, day, "due") % ONE_IN:
        return False
    if last_offer is None:
        return True
    if (day - last_offer.offered_on).days < DAYS_BETWEEN_OFFERS:
        return False
    final = final_answer(last_answers)
    skipped = final is not None and final.choice == "skipped"
    return skipped or day > last_day(last_offer, last_answers)


def reads_long_enough(day: date, first_day: date | None) -> bool:
    """Whether the first reading session with a day lies far enough back for an offer."""
    return first_day is not None and (day - first_day).days >= DAYS_READ_BEFORE_THE_FIRST


def chosen(
    account: AccountId,
    day: date,
    candidates: Sequence[ChallengeKind],
    last_kind: ChallengeKind | None,
) -> ChallengeKind | None:
    """One of the candidates, of another kind than the last one where there is one."""
    others: list[ChallengeKind] = [kind for kind in candidates if kind != last_kind]
    pool: Sequence[ChallengeKind] = others or candidates
    return pool[draw(account, day, "kind") % len(pool)] if pool else None


def standing(
    offer: ChallengeOffer, answers: Sequence[ChallengeAnswer], *, met: bool, day: date
) -> State | None:
    """What a reader is told of a challenge on a day, or None where nothing."""
    final = final_answer(answers)
    if final is None:
        postponed = any(each.day == day for each in answers)
        return None if postponed or day > last_day(offer, answers) else "offered"
    if final.choice == "skipped":
        return None
    until = last_day(offer, answers)
    if met:
        return "met" if day <= until + timedelta(days=DAYS_MET_IS_TOLD) else None
    return "accepted" if day <= until else None


def may_stand(offer: ChallengeOffer, answers: Sequence[ChallengeAnswer], day: date) -> bool:
    """Whether something can be told of the challenge, without knowing whether it is met."""
    return standing(offer, answers, met=True, day=day) is not None


def of_the_run(
    offer: ChallengeOffer, answers: Sequence[ChallengeAnswer], reads: Sequence[SessionRead]
) -> Sequence[SessionRead]:
    """What of the reading sessions counts for the run.

    That is the reading intervals that started at or after the acceptance on a day of the run,
    and the speed of a reading session that started so.
    """
    accepted = acceptance(answers)
    if accepted is None:
        return []
    since, first, until = accepted.answered_at, accepted.day, last_day(offer, answers)

    def of_it(started_at: datetime, day: date | None) -> bool:
        return day is not None and started_at >= since and first <= day <= until

    found: list[SessionRead] = []
    for each in reads:
        begun = of_it(each.started_at, each.day)
        intervals = tuple(one for one in each.intervals if of_it(one.started_at, one.day))
        if begun or intervals:
            speed = each.speed if begun else None
            found.append(replace(each, intervals=intervals, speed=speed))
    return found


def progress_of(attempt: Attempt, reads: Sequence[SessionRead]) -> Progress:
    """How far an accepted challenge is, or None while no fact gives that."""
    if acceptance(attempt.answers) is None:
        return None
    run = of_the_run(attempt.offer, attempt.answers, reads)
    return entry_of(attempt.offer.kind).progress(attempt.offer, run, attempt.answered)


@dataclass(frozen=True, slots=True)
class MetChallenge:
    id: ChallengeId
    kind: ChallengeKind
    day: date


def met_challenges(
    attempts: Sequence[Attempt], reads: Sequence[SessionRead]
) -> Sequence[MetChallenge]:
    found: list[MetChallenge] = []
    for attempt in attempts:
        progress = progress_of(attempt, reads)
        if progress is not None and progress[0] >= attempt.offer.target:
            found.append(MetChallenge(attempt.offer.id, attempt.offer.kind, progress[1]))
    return found


def points_of(met: Sequence[MetChallenge]) -> int:
    return sum(entry_of(each.kind).points for each in met)
