"""The reading time that counts, where a timer may have run on after the reader stopped.

The one place for the speeds by age and for the limits of a timer that ran on.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, timedelta
from math import ceil
from statistics import median

from dogear_derived.reading import timer_time
from dogear_derived.tiers import age_on
from dogear_domain.accounts import BirthDate
from dogear_domain.language import Language
from dogear_domain.reading import HandedInReadingSession

MINUTE = timedelta(minutes=1)
# Words a minute from each age, the highest first. To age 11 reading aloud, the 50th percentile of
# Hasbrouck and Tindal (2017); from 12 silent reading, after Spichtig and others (2017).
WORDS_FROM_AGE = (
    (17, 190),
    (15, 185),
    (12, 165),
    (11, 146),
    (10, 133),
    (9, 112),
    (8, 100),
    (7, 60),
    (0, 30),
)
AGE_WITHOUT_BIRTH_DATE = 12
# The reader's own speed: from their last reading sessions, once there are enough of them.
MOST_READS = 10
FEWEST_READS = 3
FEWEST_WORDS = 100
# Faster than this, a timer started late: nobody reads and understands a passage that fast.
MOST_WORDS_A_MINUTE = 600
# A timer ran on where it is this much over the likely time, and this many times as long.
LEAST_OVER = timedelta(minutes=10)
TIMES_OWN = 2
# Wider, because children of one age differ much.
TIMES_AGE = 3


@dataclass(frozen=True, slots=True)
class Speed:
    words_per_minute: float
    # Whether it is from the reader's own reading sessions, else the usual one for their age.
    is_own: bool


@dataclass(frozen=True, slots=True)
class EarlierRead:
    """What a handed-in reading session tells of its reader's speed."""

    session: HandedInReadingSession
    words: int
    language: Language
    # The minutes that the reader stated, if they did.
    stated: int | None


@dataclass(frozen=True, slots=True)
class ReadingTime:
    counted: timedelta
    # Whether the likely time counts in place of the timer, so the reader is asked for theirs.
    asked: bool


def usual_speed(born: BirthDate | None, day: date) -> Speed:
    age = AGE_WITHOUT_BIRTH_DATE if born is None else max(0, age_on(born, day))
    words = next(words for least, words in WORDS_FROM_AGE if age >= least)
    return Speed(float(words), is_own=False)


def reading_speed(
    session: HandedInReadingSession,
    language: Language,
    born: BirthDate | None,
    reads: Sequence[EarlierRead],
) -> Speed:
    """The speed to judge a reading session in a book of this language by.

    `reads` holds reading sessions of the same reader. Those that stopped before this one count, so
    a later one changes nothing.
    """
    usual = usual_speed(born, session.stopped_at.astimezone(UTC).date())
    speeds: list[float] = []
    for read in sorted(reads, key=lambda each: each.session.stopped_at, reverse=True):
        if read.session.stopped_at >= session.stopped_at or read.language != language:
            continue
        speed = speed_of(read, born)
        if speed is not None:
            speeds.append(speed)
        if len(speeds) == MOST_READS:
            break
    if len(speeds) < FEWEST_READS:
        return usual
    return Speed(median(speeds), is_own=True)


def speed_of(read: EarlierRead, born: BirthDate | None) -> float | None:
    """The words a minute of one reading session, or None where it says too little."""
    if read.words < FEWEST_WORDS:
        return None
    if read.stated is not None:
        return read.words / read.stated
    timer = timer_time(read.session)
    usual = usual_speed(born, read.session.stopped_at.astimezone(UTC).date())
    ran_on = ran_far_longer(timer, minutes_for(float(read.words), usual), usual)
    return None if not timer or ran_on else read.words / (timer / MINUTE)


def measured_speed(read: EarlierRead, born: BirthDate | None, *, understood: bool) -> int | None:
    """The words a minute that a reading session shows as progress, or None where it shows none.

    It is the speed of `speed_of`, of a passage that was understood and read for a minute or more.
    """
    time = timer_time(read.session) if read.stated is None else read.stated * MINUTE
    if not understood or time < MINUTE:
        return None
    speed = speed_of(read, born)
    return None if speed is None or speed > MOST_WORDS_A_MINUTE else round(speed)


def minutes_for(words: float, speed: Speed) -> timedelta:
    return timedelta(minutes=ceil(words / speed.words_per_minute))


def likely_time(words: int, pages: int, missing: int, speed: Speed) -> timedelta | None:
    """How long the words of a passage take, in whole minutes. None where no page has words."""
    if not words:
        return None
    return minutes_for(passage_words(words, pages, missing), speed)


def passage_words(words: int, pages: int, missing: int) -> float:
    """The words of the pages that were read, and of those that are named as missing.

    A missing page counts with the average words of a page that was read.
    """
    return words * (pages + missing) / pages if pages else float(words)


def ran_far_longer(timer: timedelta, likely: timedelta, speed: Speed) -> bool:
    times = TIMES_OWN if speed.is_own else TIMES_AGE
    return timer - likely >= LEAST_OVER and timer > times * likely


def reading_time(
    session: HandedInReadingSession,
    likely: timedelta | None,
    speed: Speed,
    stated: int | None,
) -> ReadingTime:
    """How long the reader read: as they stated it, else the likely time where the timer ran on."""
    if stated is not None:
        return ReadingTime(stated * MINUTE, asked=False)
    timer = timer_time(session)
    if likely is not None and ran_far_longer(timer, likely, speed):
        return ReadingTime(likely, asked=True)
    return ReadingTime(timer, asked=False)
