from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import TypedDict, Unpack
from uuid import UUID

import pytest

from dogear_derived.challenges import (
    CHALLENGES,
    Answered,
    Attempt,
    IntervalRead,
    SessionRead,
    SoFar,
    chosen,
    draw,
    entry_of,
    last_day,
    may_be_due,
    may_stand,
    met_challenges,
    of_the_run,
    points_of,
    progress_of,
    reads_long_enough,
    standing,
)
from dogear_domain.challenges import (
    KINDS,
    ChallengeAnswer,
    ChallengeChoice,
    ChallengeKind,
    ChallengeOffer,
)
from dogear_domain.identifiers import (
    AccountId,
    BookId,
    ChallengeId,
    ReadingSessionId,
    UnknownWordId,
)

ACCOUNT = AccountId(UUID(int=101))
OTHER = AccountId(UUID(int=102))
BOOK = BookId(UUID(int=1))
ANOTHER_BOOK = BookId(UUID(int=2))
START = date(2026, 3, 1)
WORDS = tuple(UnknownWordId(UUID(int=number)) for number in range(5))
DATES = tuple(START + timedelta(days=number) for number in range(3000))


def day(number: int) -> date:
    return START + timedelta(days=number)


def moment(on: int, hour: int = 16) -> datetime:
    return datetime(2026, 3, 1, hour, tzinfo=UTC) + timedelta(days=on)


class ReadOptions(TypedDict, total=False):
    """How a reading session of `read` differs from the usual one."""

    minutes: int
    speed: int
    book: BookId
    hour: int


def read(on: int, **options: Unpack[ReadOptions]) -> SessionRead:
    hour = options.get("hour", 17)
    at = moment(on, hour)
    session = ReadingSessionId(UUID(int=1000 + on * 100 + hour))
    minutes, speed = options.get("minutes", 20), options.get("speed")
    interval = IntervalRead(at, at.date(), timedelta(minutes=minutes))
    return SessionRead(session, options.get("book", BOOK), at, at.date(), (interval,), speed)


def so_far(
    reads: Sequence[SessionRead] = (),
    *,
    on: int = 40,
    book: BookId | None = BOOK,
    finished: Sequence[SessionRead] = (),
    words: Sequence[UnknownWordId] = (),
) -> SoFar:
    """`finished` are the reading sessions before the last finish of the book."""
    since = frozenset(each.session for each in reads if each.book == book and each not in finished)
    return SoFar(day(on), tuple(reads), book, since, tuple(words))


def offer(
    kind: ChallengeKind = "weekly_reading_time",
    on: int = 0,
    *,
    target: int = 100,
    number: int = 1,
) -> ChallengeOffer:
    book = BOOK if kind == "reading_speed" else None
    return ChallengeOffer(
        ChallengeId(UUID(int=number)), ACCOUNT, kind, moment(on), day(on), target, None, book
    )


def answered(choice: ChallengeChoice, on: int = 0) -> ChallengeAnswer:
    return ChallengeAnswer(choice, moment(on), day(on))


def numbers(kind: ChallengeKind, reading: SoFar) -> tuple[int, int | None] | None:
    found = entry_of(kind).numbers(reading)
    return None if found is None else (found.target, found.usual)


def test_the_list_holds_each_kind_once() -> None:
    assert tuple(entry.kind for entry in CHALLENGES) == KINDS


@pytest.mark.requirement("CHAL-003")
def test_a_challenge_is_due_on_one_day_in_three() -> None:
    due = [each for each in DATES if may_be_due(ACCOUNT, each, None, ())]

    assert 0.30 < len(due) / len(DATES) < 0.37
    assert due == [each for each in DATES if draw(ACCOUNT, each, "due") % 3 == 0]
    assert due != [each for each in DATES if may_be_due(OTHER, each, None, ())]


def drawn(at_least: int) -> int:
    """The number of the first day from this one on that is drawn."""
    return next(
        number for number in range(at_least, 200) if may_be_due(ACCOUNT, day(number), None, ())
    )


@pytest.mark.requirement("CHAL-003")
def test_seven_days_pass_between_two_offers() -> None:
    today = drawn(20)
    skipped = (answered("skipped", today - 7),)

    assert may_be_due(ACCOUNT, day(today), offer(on=today - 7), skipped)
    assert not may_be_due(ACCOUNT, day(today), offer(on=today - 6), skipped)


@pytest.mark.requirement("CHAL-003")
def test_seven_days_pass_after_the_first_reading_session() -> None:
    assert reads_long_enough(day(7), day(0))
    assert not reads_long_enough(day(6), day(0))
    assert not reads_long_enough(day(7), None)


@pytest.mark.requirement("CHAL-003")
def test_the_next_offer_waits_for_the_end_of_a_run() -> None:
    today = drawn(20)
    last = offer(on=today - 10)

    assert not may_be_due(ACCOUNT, day(today), last, (answered("accepted", today - 6),))
    assert may_be_due(ACCOUNT, day(today), last, (answered("accepted", today - 7),))


@pytest.mark.requirement("CHAL-003")
def test_an_offer_without_an_answer_lapses_after_seven_days() -> None:
    today = drawn(20)

    assert may_be_due(ACCOUNT, day(today), offer(on=today - 7), ())
    assert standing(offer(on=today - 6), (), met=False, day=day(today)) == "offered"
    assert standing(offer(on=today - 7), (), met=False, day=day(today)) is None


def share(candidates: Sequence[ChallengeKind]) -> dict[ChallengeKind, float]:
    due = [each for each in DATES if may_be_due(ACCOUNT, each, None, ())]
    found = [chosen(ACCOUNT, each, candidates, None) for each in due]
    return {kind: found.count(kind) / len(due) for kind in candidates}


@pytest.mark.requirement("CHAL-004")
def test_each_of_the_candidates_is_drawn_about_as_often() -> None:
    assert all(0.28 < part < 0.39 for part in share(KINDS).values())
    for without in KINDS:
        pair: list[ChallengeKind] = [kind for kind in KINDS if kind != without]
        assert all(0.44 < part < 0.56 for part in share(pair).values())


@pytest.mark.requirement("CHAL-004")
def test_the_kind_of_the_last_offer_is_left_out_where_another_is_possible() -> None:
    weekly: ChallengeKind = "weekly_reading_time"

    found = {chosen(ACCOUNT, each, KINDS, weekly) for each in DATES[:100]}

    assert found == {"reading_speed", "earlier_words"}
    assert chosen(ACCOUNT, START, [weekly], weekly) == weekly
    assert chosen(ACCOUNT, START, [], None) is None


@pytest.mark.requirement("CHAL-004")
def test_each_challenge_names_its_goal() -> None:
    assert [(entry.kind, entry.goal) for entry in CHALLENGES] == [
        ("reading_speed", "reading_speed"),
        ("weekly_reading_time", None),
        ("earlier_words", "vocabulary"),
    ]


def speeds(*each: int) -> list[SessionRead]:
    return [read(number, speed=speed) for number, speed in enumerate(each)]


@pytest.mark.requirement("CHAL-005")
def test_a_speed_is_asked_after_three_measured_reading_sessions() -> None:
    assert numbers("reading_speed", so_far(speeds(90, 100))) is None
    assert numbers("reading_speed", so_far([*speeds(90, 100), read(5)])) is None
    assert numbers("reading_speed", so_far(speeds(90, 100, 110))) == (115, 100)


@pytest.mark.requirement("CHAL-005")
def test_the_median_is_that_of_the_last_ten() -> None:
    reads = speeds(10, 100, 100, 100, 100, 100, 120, 120, 120, 120, 120)

    assert numbers("reading_speed", so_far(reads)) == (127, 110)


@pytest.mark.requirement("CHAL-005")
@pytest.mark.parametrize(("usual", "target"), [(100, 115), (7, 9), (260, 299)])
def test_the_step_is_rounded_up(usual: int, target: int) -> None:
    assert numbers("reading_speed", so_far(speeds(usual, usual, usual))) == (target, usual)


@pytest.mark.requirement("CHAL-005")
def test_no_speed_above_three_hundred_is_asked() -> None:
    assert numbers("reading_speed", so_far(speeds(260, 260, 261, 261))) == (300, 260)
    assert numbers("reading_speed", so_far(speeds(261, 261, 261))) is None


@pytest.mark.requirement("CHAL-005")
def test_only_the_book_since_its_last_finish_counts() -> None:
    reads = speeds(100, 100, 100)

    assert numbers("reading_speed", so_far(reads, finished=reads[:1])) is None
    assert numbers("reading_speed", so_far(reads, book=None)) is None
    assert numbers("reading_speed", so_far(reads, book=ANOTHER_BOOK)) is None


def week(*minutes: tuple[int, int]) -> SoFar:
    """Each with the days before the day of the offer and its minutes."""
    return so_far([read(40 - before, minutes=of) for before, of in minutes])


@pytest.mark.requirement("CHAL-006")
def test_the_usual_week_is_the_average_of_those_with_reading() -> None:
    assert numbers("weekly_reading_time", week()) is None
    assert numbers("weekly_reading_time", week((1, 100))) == (125, 100)
    assert numbers("weekly_reading_time", week((1, 100), (8, 102))) == (130, 101)


@pytest.mark.requirement("CHAL-006")
def test_the_four_weeks_before_the_day_count() -> None:
    assert numbers("weekly_reading_time", week((28, 100))) == (125, 100)
    assert numbers("weekly_reading_time", week((29, 100))) is None
    assert numbers("weekly_reading_time", week((0, 100))) is None


@pytest.mark.requirement("CHAL-006")
@pytest.mark.parametrize(
    ("usual", "target"), [(101, 130), (4, 30), (200, 210), (209, 210), (210, None), (300, None)]
)
def test_the_minutes_that_are_asked_have_bounds(usual: int, target: int | None) -> None:
    found = numbers("weekly_reading_time", week((1, usual)))

    assert (None if found is None else found[0]) == target


@pytest.mark.requirement("CHAL-007")
def test_a_check_of_words_takes_five_words() -> None:
    assert numbers("earlier_words", so_far(words=WORDS[:4])) is None
    assert numbers("earlier_words", so_far(words=WORDS)) == (4, None)


def accepted(
    kind: ChallengeKind,
    *,
    target: int = 100,
    right: Sequence[Answered] = (),
    number: int = 1,
) -> Attempt:
    """Accepted on day 0 at 16:00."""
    made = offer(kind, target=target, number=number)
    return Attempt(made, (answered("accepted"),), tuple(right))


@pytest.mark.requirement("CHAL-008")
def test_the_run_holds_the_reading_sessions_that_started_after_the_acceptance() -> None:
    just_before = moment(0) - timedelta(seconds=1)
    before = SessionRead(
        ReadingSessionId(UUID(int=1)),
        BOOK,
        just_before,
        day(0),
        (IntervalRead(just_before, day(0), timedelta(minutes=20)),),
        None,
    )
    first = read(0, hour=16)
    # Runs past midnight, and counts on the day on which it started.
    last = read(6, hour=23, minutes=90)
    late = read(7, hour=1)
    undated = replace(
        read(1), day=None, intervals=(IntervalRead(moment(1, 17), None, timedelta(minutes=20)),)
    )
    attempt = accepted("weekly_reading_time")

    found = of_the_run(attempt.offer, attempt.answers, [before, first, last, late, undated])

    assert found == [first, last]
    assert of_the_run(attempt.offer, (), [first]) == []


@pytest.mark.requirement("CHAL-008")
def test_a_late_acceptance_runs_seven_days_from_its_own_day() -> None:
    answers = (answered("accepted", 19),)

    assert last_day(offer(), answers) == day(25)
    assert standing(offer(), answers, met=False, day=day(25)) == "accepted"
    assert standing(offer(), answers, met=False, day=day(26)) is None


@pytest.mark.requirement("CHAL-005")
def test_one_reading_session_of_the_run_in_the_book_meets_a_speed() -> None:
    attempt = accepted("reading_speed", target=115)

    short = progress_of(attempt, [read(1, speed=114), read(2, speed=200, book=ANOTHER_BOOK)])
    met = progress_of(attempt, [read(1, speed=114), read(2, speed=115), read(3, speed=130)])

    assert short == (114, day(1))
    assert met == (130, day(2))
    assert progress_of(attempt, [read(1)]) is None


@pytest.mark.requirement("CHAL-006")
def test_the_reading_times_of_the_run_together_meet_a_week() -> None:
    attempt = accepted("weekly_reading_time", target=125)

    short = progress_of(attempt, [read(1, minutes=60), read(1, minutes=64, hour=18)])
    met = progress_of(attempt, [read(1, minutes=60), read(2, minutes=65), read(3, minutes=5)])

    assert short == (124, day(1))
    assert met == (130, day(2))
    assert progress_of(attempt, []) is None


def rights(marks: str) -> list[Answered]:
    """One answer a day, right where the mark is a plus."""
    return [Answered(day(number + 1), mark == "+") for number, mark in enumerate(marks)]


@pytest.mark.requirement("CHAL-007")
def test_four_right_answers_meet_a_check_of_words() -> None:
    three = accepted("earlier_words", target=4, right=rights("+++--"))
    four = accepted("earlier_words", target=4, right=rights("++++"))
    none = accepted("earlier_words", target=4, right=rights("-"))

    assert progress_of(three, []) == (3, day(5))
    assert progress_of(four, []) == (4, day(4))
    assert progress_of(none, []) == (0, day(1))
    assert progress_of(accepted("earlier_words", target=4), []) is None


@pytest.mark.requirement("CHAL-009", "SCORE-005")
def test_each_met_challenge_earns_the_points_of_its_kind() -> None:
    attempts = [
        accepted("reading_speed", target=115, number=1),
        accepted("weekly_reading_time", target=20, number=2),
        accepted("earlier_words", target=4, right=rights("++++"), number=3),
    ]

    met = met_challenges(attempts, [read(1, speed=115)])

    assert [(each.kind, each.day) for each in met] == [
        ("reading_speed", day(1)),
        ("weekly_reading_time", day(1)),
        ("earlier_words", day(4)),
    ]
    assert points_of(met) == 30 + 40 + 15


@pytest.mark.requirement("CHAL-009", "SCORE-005")
def test_a_challenge_that_was_not_accepted_or_not_met_earns_nothing() -> None:
    reads = [read(1, speed=200, minutes=200)]
    missed = accepted("weekly_reading_time", target=201)
    others = [Attempt(offer(), (answered(choice),), ()) for choice in ("skipped", "postponed")]

    assert met_challenges([missed, *others, Attempt(offer(), (), ())], reads) == []


@pytest.mark.requirement("CHAL-010")
def test_a_met_challenge_is_told_for_a_week_after_its_last_day() -> None:
    answers = (answered("accepted"),)

    assert standing(offer(), answers, met=True, day=day(0)) == "met"
    assert standing(offer(), answers, met=True, day=day(13)) == "met"
    assert standing(offer(), answers, met=True, day=day(14)) is None
    assert may_stand(offer(), answers, day(13))
    assert not may_stand(offer(), answers, day(14))


@pytest.mark.requirement("CHAL-011")
def test_a_postponed_offer_is_told_again_on_the_next_day() -> None:
    answers = (answered("postponed", 1),)

    assert standing(offer(), answers, met=False, day=day(1)) is None
    assert standing(offer(), answers, met=False, day=day(2)) == "offered"
    assert standing(offer(), answers, met=False, day=day(7)) is None


@pytest.mark.requirement("CHAL-011")
def test_an_acceptance_after_a_postponement_on_the_same_day_is_told() -> None:
    answers = (answered("postponed", 1), answered("accepted", 1))

    assert standing(offer(), answers, met=False, day=day(1)) == "accepted"


@pytest.mark.requirement("CHAL-011")
def test_a_skipped_challenge_is_not_told() -> None:
    assert standing(offer(), (answered("skipped"),), met=False, day=day(0)) is None
    assert not may_stand(offer(), (answered("skipped"),), day(0))
