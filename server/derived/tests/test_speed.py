from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.speed import (
    EarlierRead,
    ReadingTime,
    Speed,
    likely_time,
    measured_speed,
    passage_words,
    reading_speed,
    reading_time,
    usual_speed,
)
from dogear_domain.accounts import BirthDate
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.language import Language
from dogear_domain.reading import CompletedWithoutSummary

START = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
SECOND = timedelta(seconds=1)
DUTCH = Language("nl")
ENGLISH = Language("en")
# Eight years old on the day of each reading session here: 100 words a minute.
BORN = BirthDate(date(2018, 1, 1))
BY_AGE = Speed(100.0, is_own=False)


def session(number: int, timer: timedelta = 20 * MINUTE) -> CompletedWithoutSummary:
    """The reading session of day `number`, with a timer that ran this long."""
    started = START + number * DAY
    return CompletedWithoutSummary(
        id=ReadingSessionId(UUID(int=number)),
        reader=AccountId(UUID(int=100)),
        book=BookId(UUID(int=200)),
        started_at=started,
        stopped_at=started + timer,
        completed_at=started + timer,
    )


def earlier(
    number: int,
    words: int = 2000,
    minutes: int = 20,
    language: Language = DUTCH,
    stated: int | None = None,
) -> EarlierRead:
    return EarlierRead(session(number, minutes * MINUTE), words, language, stated)


def speed_of(*reads: EarlierRead, on: int = 30) -> Speed:
    return reading_speed(session(on), DUTCH, BORN, reads)


@pytest.mark.requirement("SPEED-004")
@pytest.mark.parametrize(
    ("age", "words"),
    [
        (0, 30),
        (6, 30),
        (7, 60),
        (8, 100),
        (9, 112),
        (10, 133),
        (11, 146),
        (12, 165),
        (14, 165),
        (15, 185),
        (16, 185),
        (17, 190),
        (40, 190),
    ],
)
def test_the_usual_speed_goes_with_the_age(age: int, words: int) -> None:
    day = date(2026, 3, 14)
    born = BirthDate(date(day.year - age, day.month, day.day))

    assert usual_speed(born, day) == Speed(float(words), is_own=False)


@pytest.mark.requirement("SPEED-004")
def test_the_speed_of_an_age_holds_from_the_birthday() -> None:
    born = BirthDate(date(2018, 3, 15))

    assert usual_speed(born, date(2026, 3, 14)).words_per_minute == 60
    assert usual_speed(born, date(2026, 3, 15)).words_per_minute == 100


@pytest.mark.requirement("SPEED-004")
def test_without_a_birth_date_the_speed_of_age_12_holds() -> None:
    assert usual_speed(None, date(2026, 3, 14)) == Speed(165.0, is_own=False)


@pytest.mark.requirement("SPEED-001")
def test_three_earlier_reading_sessions_give_the_reader_their_own_speed() -> None:
    reads = [earlier(1, words=1000), earlier(2, words=1600), earlier(3, words=4000)]

    assert speed_of(*reads) == Speed(80.0, is_own=True)
    assert speed_of(*reads[:2]) == BY_AGE


@pytest.mark.requirement("SPEED-001")
def test_the_last_ten_earlier_reading_sessions_count() -> None:
    old = [earlier(number, words=4000) for number in range(1, 7)]
    recent = [earlier(number, words=1000) for number in range(7, 12)]
    newer = [earlier(number, words=2000) for number in range(12, 17)]

    assert speed_of(*old, *recent, *newer) == Speed(75.0, is_own=True)


@pytest.mark.requirement("SPEED-001")
def test_a_reading_session_under_100_words_does_not_count() -> None:
    reads = [earlier(1, words=1000), earlier(2, words=1000)]

    assert speed_of(*reads, earlier(3, words=99, minutes=1)) == BY_AGE
    assert speed_of(*reads, earlier(3, words=100, minutes=1)) == Speed(50.0, is_own=True)


@pytest.mark.requirement("SPEED-001")
def test_a_reading_session_in_another_language_does_not_count() -> None:
    reads = [earlier(1), earlier(2), earlier(3, language=ENGLISH)]

    assert speed_of(*reads) == BY_AGE


@pytest.mark.requirement("SPEED-001")
def test_only_reading_sessions_that_stopped_earlier_count() -> None:
    reads = [earlier(1), earlier(2), earlier(3), earlier(4, words=200)]

    assert speed_of(*reads, on=3) == BY_AGE
    assert speed_of(*reads, on=4) == Speed(100.0, is_own=True)


@pytest.mark.requirement("SPEED-001")
def test_a_reading_session_without_a_timer_does_not_count() -> None:
    reads = [earlier(1), earlier(2), earlier(3, minutes=0)]

    assert speed_of(*reads) == BY_AGE


@pytest.mark.requirement("SPEED-001")
def test_a_timer_that_ran_far_too_long_counts_once_its_time_is_stated() -> None:
    reads = [earlier(1, words=1000), earlier(2, words=1000)]
    # 2000 words take 20 minutes at the speed for the age.
    ran_on = earlier(3, minutes=100)
    stated = earlier(3, minutes=100, stated=10)

    assert speed_of(*reads, ran_on) == BY_AGE
    assert speed_of(*reads, stated) == Speed(50.0, is_own=True)


@pytest.mark.requirement("SPEED-002")
@pytest.mark.parametrize(
    ("words", "pages", "missing", "minutes"),
    [
        (2000, 8, 0, 20),
        (2001, 8, 0, 21),
        (1, 1, 0, 1),
        (1000, 4, 2, 15),
        (1000, 3, 1, 14),
    ],
)
def test_the_likely_time_is_the_words_over_the_speed(
    words: int, pages: int, missing: int, minutes: int
) -> None:
    assert likely_time(words, pages, missing, BY_AGE) == minutes * MINUTE


@pytest.mark.requirement("SPEED-002")
@pytest.mark.parametrize("pages", [0, 3])
def test_pages_without_words_give_no_likely_time(pages: int) -> None:
    assert likely_time(0, pages, 1, BY_AGE) is None


@pytest.mark.requirement("SPEED-003")
@pytest.mark.parametrize(
    ("timer", "likely", "is_own", "taken"),
    [
        (100, 20, False, True),
        (60, 20, False, False),
        (61, 20, False, True),
        (40, 20, True, False),
        (41, 20, True, True),
        (11, 2, False, False),
        (12, 2, False, True),
        (12, 2, True, True),
    ],
)
def test_a_far_longer_timer_counts_as_the_likely_time(
    timer: int, likely: int, *, is_own: bool, taken: bool
) -> None:
    speed = Speed(100.0, is_own=is_own)

    given = reading_time(session(1, timer * MINUTE), likely * MINUTE, speed, None)

    assert given == ReadingTime((likely if taken else timer) * MINUTE, asked=taken)


@pytest.mark.requirement("SPEED-003")
@pytest.mark.parametrize(("over", "asked"), [(10 * MINUTE - SECOND, False), (10 * MINUTE, True)])
def test_the_timer_is_ten_minutes_more_before_it_is_taken_as_far_longer(
    over: timedelta, *, asked: bool
) -> None:
    given = reading_time(session(1, 2 * MINUTE + over), 2 * MINUTE, BY_AGE, None)

    assert given.asked is asked


@pytest.mark.requirement("SPEED-003")
@pytest.mark.parametrize("stated", [1, 20, 100])
def test_a_stated_time_counts(stated: int) -> None:
    given = reading_time(session(1, 100 * MINUTE), 20 * MINUTE, BY_AGE, stated)

    assert given == ReadingTime(stated * MINUTE, asked=False)


@pytest.mark.requirement("SPEED-003")
def test_without_a_likely_time_the_timer_counts() -> None:
    given = reading_time(session(1, 100 * MINUTE), None, BY_AGE, None)

    assert given == ReadingTime(100 * MINUTE, asked=False)


def measured(
    words: int = 2000,
    timer: timedelta = 20 * MINUTE,
    stated: int | None = None,
    *,
    understood: bool = True,
) -> int | None:
    read = EarlierRead(session(1, timer), words, DUTCH, stated)
    return measured_speed(read, BORN, understood=understood)


@pytest.mark.requirement("STAT-001")
def test_the_speed_of_a_reading_session_is_its_words_a_minute() -> None:
    assert measured() == 100
    assert measured(words=99, timer=MINUTE) is None
    assert measured(words=100, timer=MINUTE) == 100


@pytest.mark.requirement("STAT-001")
def test_a_stated_time_gives_the_speed_in_place_of_the_timer() -> None:
    assert measured(stated=10) == 200


@pytest.mark.requirement("STAT-001")
def test_a_timer_that_ran_on_gives_no_speed_without_a_stated_time() -> None:
    assert measured(timer=100 * MINUTE) is None
    assert measured(timer=100 * MINUTE, stated=25) == 80


@pytest.mark.requirement("STAT-001")
def test_a_reading_session_that_was_not_understood_has_no_speed() -> None:
    assert measured(understood=False) is None


@pytest.mark.requirement("STAT-001")
def test_a_reading_session_under_a_minute_has_no_speed() -> None:
    assert measured(words=100, timer=MINUTE - SECOND) is None
    assert measured(words=100, timer=timedelta(0)) is None
    assert measured(words=100, timer=MINUTE) == 100
    assert measured(words=100, timer=10 * SECOND, stated=1) == 100


@pytest.mark.requirement("STAT-001")
@pytest.mark.parametrize(("words", "speed"), [(600, 600), (601, None)])
def test_more_than_600_words_a_minute_is_no_speed(words: int, speed: int | None) -> None:
    assert measured(words=words, timer=MINUTE) == speed


@pytest.mark.requirement("STAT-001")
def test_a_speed_is_a_whole_number() -> None:
    assert measured(words=2000, timer=30 * MINUTE) == 67


@pytest.mark.requirement("STAT-001")
def test_a_missing_page_counts_in_the_speed() -> None:
    # Two pages of 1000 words and one between them that is missing.
    assert measured(words=round(passage_words(2000, 2, 1))) == 150
