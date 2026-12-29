from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.reading import since_last_finish
from dogear_derived.score import Part, Score
from dogear_derived.statistics import (
    ListedSession,
    SessionFigures,
    Statistic,
    as_statistics,
    days_read,
    figures,
    of_listed_session,
    of_reading_session,
    of_session,
    total,
    usual_figures,
)
from dogear_domain.identifiers import AccountId, BookId, ReadingSessionId
from dogear_domain.reading import CompletedWithoutSummary, FinishedBook

START = datetime(2026, 3, 1, 16, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
READER = AccountId(UUID(int=1))
FOX = BookId(UUID(int=10))
CROW = BookId(UUID(int=11))


def session(nth: int, day: int, book: BookId = FOX) -> CompletedWithoutSummary:
    stopped_at = START + timedelta(days=day)
    return CompletedWithoutSummary(
        ReadingSessionId(UUID(int=100 + nth)),
        READER,
        book,
        stopped_at - 20 * MINUTE,
        stopped_at=stopped_at,
        completed_at=stopped_at + MINUTE,
    )


@pytest.mark.requirement("SES-011")
@pytest.mark.parametrize(
    ("finish", "counts"),
    [(-MINUTE, True), (timedelta(0), True), (MINUTE, False)],
    ids=["finished before the stop", "finished at the stop", "finished after the stop"],
)
def test_a_finish_of_the_book_starts_the_selection_afresh(
    finish: timedelta, *, counts: bool
) -> None:
    only = session(1, day=1)
    finished = FinishedBook(READER, FOX, only.stopped_at + finish)

    assert since_last_finish([only], [finished], FOX) == ([only] if counts else [])


@pytest.mark.requirement("SES-011")
def test_the_selection_holds_each_reading_session_of_the_book_since_the_last_finish() -> None:
    before, between, after = session(1, day=1), session(2, day=3), session(3, day=5)
    other = session(4, day=5, book=CROW)
    finishes = [
        FinishedBook(READER, FOX, START + timedelta(days=4)),
        FinishedBook(READER, FOX, START + timedelta(days=2)),
        FinishedBook(READER, CROW, START + timedelta(days=6)),
    ]

    assert since_last_finish([before, between, after, other], finishes, FOX) == [after]
    assert since_last_finish([before, between, other], [], FOX) == [before, between]


@pytest.mark.requirement("SES-011")
def test_no_reading_session_gives_zeros_and_no_score() -> None:
    assert as_statistics(total([], 0)) == [
        Statistic("reading_sessions", 0),
        Statistic("reading_minutes", 0),
        Statistic("pages", 0),
    ]


@pytest.mark.requirement("SES-011")
def test_the_statistics_of_reading_sessions_are_summed() -> None:
    half = timedelta(seconds=30)
    one = of_session(10 * MINUTE + half, 3, Score((Part("reading", 20),)))
    two = of_session(5 * MINUTE + half, 4, Score((Part("reading", 10), Part("summary", 15))))

    # The times are summed before they are cut to whole minutes.
    # The pages are those read together: the two share one.
    assert as_statistics(total([one, two], 6)) == [
        Statistic("reading_sessions", 2),
        Statistic("reading_minutes", 16),
        Statistic("pages", 6),
        Statistic("points", 45),
        Statistic("average_pages", 4),
    ]


@pytest.mark.requirement("SES-016")
def test_the_days_read_are_the_different_days_of_the_reading_sessions() -> None:
    first = replace(session(1, day=1), day=date(2026, 3, 2))
    same_day = replace(session(2, day=1), day=date(2026, 3, 2))
    next_day = replace(session(3, day=2), day=date(2026, 3, 3))

    assert days_read([]) == 0
    assert days_read([first, same_day]) == 1
    assert days_read([first, same_day, next_day]) == 2


@pytest.mark.requirement("SES-016")
def test_a_reading_session_without_a_day_counts_on_the_date_of_its_start_in_utc() -> None:
    # It started on 2 March at 15:40 in UTC.
    without = session(1, day=1)
    same = replace(session(2, day=1), day=date(2026, 3, 2))
    other = replace(session(3, day=1), day=date(2026, 3, 3))

    assert days_read([without]) == 1
    assert days_read([without, same]) == 1
    assert days_read([without, other]) == 2


def pages_of(*each: int, together: int | None = None) -> dict[str, int]:
    """The statistics of reading sessions of 1 minute that read so many pages."""
    sessions = [of_session(MINUTE, pages, None) for pages in each]
    found = as_statistics(total(sessions, sum(each) if together is None else together))
    return {statistic.key: statistic.value for statistic in found}


@pytest.mark.requirement("SES-016")
@pytest.mark.parametrize(
    ("each", "average"),
    [((3, 4), 4), ((3, 3, 4), 3), ((2, 3), 3), ((5, 0, 0), 5)],
    ids=["half rounds up", "a third", "half of an even number", "without pages left out"],
)
def test_the_average_of_pages_is_over_the_reading_sessions_with_pages(
    each: tuple[int, ...], average: int
) -> None:
    assert pages_of(*each)["average_pages"] == average


@pytest.mark.requirement("SES-016")
def test_without_a_reading_session_with_pages_there_is_no_average() -> None:
    assert "average_pages" not in pages_of(0, 0)


@pytest.mark.requirement("SES-016")
def test_a_page_that_two_reading_sessions_share_counts_in_both_for_the_average() -> None:
    found = pages_of(2, 2, together=3)

    assert (found["pages"], found["average_pages"]) == (3, 2)


@pytest.mark.requirement("SES-016")
def test_the_new_statistics_follow_the_points_in_their_order() -> None:
    one = of_session(MINUTE, 3, Score((Part("reading", 2),)))

    assert [each.key for each in as_statistics(total([one], 3, days_read=1, words_learned=2))] == [
        "reading_sessions",
        "reading_minutes",
        "pages",
        "points",
        "days_read",
        "average_pages",
        "words_learned",
    ]


@pytest.mark.requirement("SCORE-006")
@pytest.mark.parametrize("score", [None, Score(())], ids=["no score", "nothing earned"])
def test_without_points_there_is_no_statistic_of_them(score: Score | None) -> None:
    one = of_session(MINUTE, 0, score)

    assert "points" not in {each.key for each in as_statistics(one)}


@pytest.mark.requirement("STAT-004", "API-003")
def test_one_reading_session_over_time_has_the_statistics_that_it_has() -> None:
    time = 20 * MINUTE + timedelta(seconds=59)

    assert of_reading_session(time, speed=100, understanding=67, share=0) == [
        Statistic("reading_minutes", 20),
        Statistic("reading_speed", 100),
        Statistic("understanding", 67),
        Statistic("right_inferential_answers", 0),
    ]
    assert of_reading_session(time, speed=None, understanding=None, share=None) == [
        Statistic("reading_minutes", 20)
    ]


@pytest.mark.requirement("STAT-009")
def test_the_words_learned_are_a_statistic_of_a_reading_session_where_there_are_some() -> None:
    found = of_reading_session(MINUTE, None, None, None, words_learned=4)

    assert found == [Statistic("reading_minutes", 1), Statistic("words_learned", 4)]


def told(
    understanding: int | None = None,
    speed: int | None = None,
    unknown_words: int | None = None,
    words: int = 400,
) -> SessionFigures:
    return SessionFigures(understanding, speed, unknown_words, words)


@pytest.mark.requirement("STAT-016")
@pytest.mark.parametrize(
    ("one", "key"),
    [
        (told(understanding=67), "understanding"),
        (told(speed=100), "reading_speed"),
        (told(unknown_words=1), "unknown_words_rate"),
    ],
    ids=["understanding", "speed", "unknown words"],
)
def test_a_figure_shows_from_three_reading_sessions_that_have_it(
    one: SessionFigures, key: str
) -> None:
    assert figures([one, one, told()]) == []
    assert [each.key for each in figures([one, one, one])] == [key]


@pytest.mark.requirement("STAT-016")
@pytest.mark.parametrize(
    ("values", "mean"), [((67, 67, 100), 78), ((0, 0, 1, 1), 1)], ids=["down", "half up"]
)
def test_the_understanding_of_a_book_is_the_mean_rounded_half_up(
    values: tuple[int, ...], mean: int
) -> None:
    found = figures([told(understanding=value) for value in values])

    assert found == [Statistic("understanding", mean)]


@pytest.mark.requirement("STAT-016")
@pytest.mark.parametrize(
    ("values", "median"),
    [((100, 90, 200), 100), ((90, 100, 101, 200), 101)],
    ids=["odd", "even, half up"],
)
def test_the_speed_of_a_book_is_the_median_rounded_half_up(
    values: tuple[int, ...], median: int
) -> None:
    found = figures([told(speed=value) for value in values])

    assert found == [Statistic("reading_speed", median)]


@pytest.mark.requirement("STAT-016")
@pytest.mark.parametrize(
    ("sessions", "rate"),
    [
        ([(1, 400), (1, 400), (1, 400)], 25),
        ([(1, 100), (1, 2000), (1, 2000)], 7),
        ([(0, 400), (0, 400), (0, 400)], 0),
        # 1 in 4000 words is 2.5 tenths.
        ([(1, 1000), (0, 1000), (0, 2000)], 3),
    ],
    ids=["3 in 1200", "of all words together", "none named", "half up"],
)
def test_the_unknown_words_are_a_rate_of_all_words_in_tenths(
    sessions: list[tuple[int, int]], rate: int
) -> None:
    found = figures([told(unknown_words=named, words=words) for named, words in sessions])

    assert found == [Statistic("unknown_words_rate", rate)]


@pytest.mark.requirement("STAT-016")
def test_one_without_a_search_for_words_counts_neither_in_the_words_nor_in_the_rate() -> None:
    searched = [told(unknown_words=1) for _ in range(3)]

    assert figures([*searched, told(words=5000)]) == figures(searched)


@pytest.mark.requirement("STAT-016")
def test_the_figures_stand_in_one_order() -> None:
    found = figures([told(understanding=100, speed=90, unknown_words=1) for _ in range(3)])

    assert [each.key for each in found] == ["understanding", "reading_speed", "unknown_words_rate"]


@pytest.mark.requirement("STAT-017")
def test_the_usual_figures_are_those_of_the_last_ten_that_have_each_figure() -> None:
    oldest = told(understanding=0, speed=500)
    both = [told(understanding=100, speed=100) for _ in range(9)]
    # The newest one lacks a speed, and takes no place in it.
    newest = told(understanding=100)

    found = usual_figures([oldest, *both, newest])

    # The oldest is the eleventh with an understanding and the tenth with a speed.
    assert found == [Statistic("understanding", 100), Statistic("reading_speed", 100)]
    assert usual_figures([oldest, *both[:2]]) == [
        Statistic("understanding", 67),
        Statistic("reading_speed", 100),
    ]


@pytest.mark.requirement("STAT-017")
def test_the_oldest_of_eleven_that_have_a_figure_does_not_count() -> None:
    later = [told(understanding=100) for _ in range(10)]

    assert usual_figures([told(understanding=0), *later]) == [Statistic("understanding", 100)]
    assert usual_figures([told(understanding=0), *later[1:]]) == [Statistic("understanding", 90)]


@pytest.mark.requirement("STAT-017")
def test_two_reading_sessions_give_no_usual_figure_and_three_give_one() -> None:
    one = told(understanding=67)

    assert usual_figures([one, one]) == []
    assert usual_figures([one, one, one]) == [Statistic("understanding", 67)]


@pytest.mark.requirement("STAT-015", "API-003")
def test_a_listed_reading_session_has_the_statistics_that_it_has() -> None:
    time = 20 * MINUTE + timedelta(seconds=59)
    full = ListedSession(
        time,
        points=0,
        understanding=67,
        pages=4,
        speed=100,
        right_inferential=50,
        unknown_words=0,
    )

    assert of_listed_session(full) == [
        Statistic("reading_minutes", 20),
        Statistic("points", 0),
        Statistic("understanding", 67),
        Statistic("right_inferential_answers", 50),
        Statistic("pages", 4),
        Statistic("reading_speed", 100),
        Statistic("unknown_words", 0),
    ]
    assert of_listed_session(ListedSession(MINUTE, pages=0)) == [Statistic("reading_minutes", 1)]
