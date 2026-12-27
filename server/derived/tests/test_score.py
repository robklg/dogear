from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.score import (
    PRACTICES,
    DayDone,
    Done,
    Part,
    PartKey,
    Score,
    balance,
    reading_points,
    right_inferential_share,
    score,
    total_earned,
    understanding,
    understanding_held,
)
from dogear_derived.streak import brings_to_streak_day
from dogear_derived.tiers import ages_of
from dogear_domain.accounts import Tier
from dogear_domain.assessment import (
    Answer,
    Assessment,
    ModelId,
    Origin,
    Question,
    RubricVersion,
)
from dogear_domain.identifiers import AssessmentId, QuestionId, ReadingSessionId

NOW = datetime(2026, 3, 14, 16, 30, tzinfo=UTC)
RIGHT = True
WRONG = False


def question(number: int) -> Question:
    return Question(QuestionId(UUID(int=number)), "What?", ("a", "b", "c"), 0, "quote", 1)


def assessment(questions: int) -> Assessment:
    return Assessment(
        AssessmentId(UUID(int=5)),
        ReadingSessionId(UUID(int=4)),
        findings=(),
        questions=[question(number) for number in range(questions)],
        origin=Origin(ModelId("model-a"), RubricVersion("assessment-1")),
        assessed_at=NOW,
    )


def answers(*right: bool) -> list[Answer]:
    return [
        Answer(QuestionId(UUID(int=number)), 0 if is_right else 1, NOW)
        for number, is_right in enumerate(right)
    ]


@pytest.mark.requirement("SCORE-001")
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (answers(RIGHT, RIGHT, RIGHT), 100),
        (answers(RIGHT, WRONG, RIGHT), 67),
        (answers(WRONG, WRONG, RIGHT), 33),
        (answers(WRONG, WRONG, WRONG), 0),
    ],
)
def test_each_wrong_answer_takes_a_third(given: list[Answer], expected: int) -> None:
    assert understanding(assessment(3), given) == expected


@pytest.mark.requirement("SCORE-001")
@pytest.mark.parametrize("questions", [1, 2])
def test_a_wrong_answer_takes_a_third_also_of_fewer_questions(questions: int) -> None:
    given = answers(WRONG, RIGHT)[:questions]

    assert understanding(assessment(questions), given) == 67


@pytest.mark.requirement("SCORE-001")
def test_there_is_no_understanding_while_a_question_is_open() -> None:
    assert understanding(assessment(3), answers(RIGHT, RIGHT)) is None


@pytest.mark.requirement("SCORE-001")
def test_a_summary_without_a_question_is_understood_fully() -> None:
    assert understanding(assessment(0), []) == 100


def of_both_kinds() -> Assessment:
    """Three basic questions, numbered from 0, and two inferential ones."""
    given = assessment(3)
    inferential = [replace(question(number), kind="inferential") for number in (3, 4)]
    return replace(given, questions=[*given.questions, *inferential])


def one_inferential() -> Assessment:
    given = of_both_kinds()
    return replace(given, questions=given.questions[:-1])


@pytest.mark.requirement("SCORE-001")
def test_an_answer_to_an_inferential_question_changes_nothing() -> None:
    given = answers(RIGHT, WRONG, RIGHT, WRONG, WRONG)

    assert understanding(of_both_kinds(), given) == 67


@pytest.mark.requirement("SCORE-001")
def test_an_open_inferential_question_holds_nothing_back() -> None:
    assert understanding(of_both_kinds(), answers(RIGHT, RIGHT, RIGHT)) == 100


@pytest.mark.requirement("SCORE-001")
def test_an_open_basic_question_holds_the_understanding_back() -> None:
    given = answers(RIGHT, RIGHT, RIGHT, RIGHT, RIGHT)

    assert understanding(of_both_kinds(), [given[0], given[1], *given[3:]]) is None


@pytest.mark.requirement("SCORE-001")
def test_there_is_no_understanding_without_an_assessment() -> None:
    assert understanding(None, []) is None


@pytest.mark.requirement("STAT-001")
@pytest.mark.parametrize(
    ("value", "held"),
    [(100, True), (67, True), (60, True), (59, False), (33, False), (0, False), (None, False)],
)
def test_the_understanding_holds_from_60(value: int | None, *, held: bool) -> None:
    assert understanding_held(value) is held


@pytest.mark.requirement("STAT-002")
@pytest.mark.parametrize(
    ("right", "share"),
    [((RIGHT, RIGHT), 100), ((RIGHT, WRONG), 50), ((WRONG, WRONG), 0)],
)
def test_the_share_is_of_the_right_inferential_answers(
    right: tuple[bool, bool], share: int
) -> None:
    given = answers(RIGHT, RIGHT, RIGHT, *right)

    assert right_inferential_share(of_both_kinds(), given) == share


@pytest.mark.requirement("STAT-002")
def test_one_inferential_question_gives_all_or_nothing() -> None:
    given = answers(RIGHT, RIGHT, RIGHT, RIGHT)

    assert right_inferential_share(one_inferential(), given) == 100


@pytest.mark.requirement("STAT-002")
def test_there_is_no_share_while_an_inferential_question_is_open() -> None:
    assert right_inferential_share(of_both_kinds(), answers(RIGHT, RIGHT, RIGHT, RIGHT)) is None


@pytest.mark.requirement("STAT-002")
def test_there_is_no_share_without_an_inferential_question() -> None:
    assert right_inferential_share(assessment(3), answers(RIGHT, RIGHT, RIGHT)) is None
    assert right_inferential_share(None, []) is None


@pytest.mark.requirement("STAT-002")
def test_an_answer_to_a_basic_question_changes_no_share() -> None:
    given = answers(WRONG, WRONG, WRONG, RIGHT, RIGHT)

    assert right_inferential_share(of_both_kinds(), given) == 100
    assert right_inferential_share(of_both_kinds(), given[3:]) == 100


NO_TIME = timedelta(0)


def done(
    reading_time: timedelta = NO_TIME,
    *,
    told: bool = True,
    before: int = 0,
    summary: bool = False,
) -> Done:
    return Done(
        days=(DayDone(before, reading_time),),
        told=told,
        summary=summary,
        questions=(),
        answers=(),
    )


def answered(asked: Assessment, *right: bool, of: Done | None = None) -> Done:
    """What was done, with these questions and an answer to each of the first ones."""
    return replace(of or done(), questions=asked.questions, answers=answers(*right))


def minutes(number: int) -> timedelta:
    return timedelta(minutes=number)


def part_of(found: Score, key: PartKey) -> Part | None:
    return next((each for each in found.parts if each.key == key), None)


@pytest.mark.requirement("SCORE-003")
@pytest.mark.parametrize(
    ("read", "points", "limited"),
    [
        (timedelta(0), 0, False),
        (timedelta(seconds=59), 0, False),
        (minutes(1), 2, False),
        (minutes(4), 8, False),
        (minutes(5), 10, False),
        (minutes(29), 58, False),
        (minutes(30), 60, False),
        (minutes(31), 60, True),
        (minutes(100), 60, True),
    ],
)
def test_each_full_minute_earns_two_points_up_to_thirty_minutes(
    read: timedelta, points: int, *, limited: bool
) -> None:
    assert score(done(read)).parts == (Part("reading", points, limited),)


@pytest.mark.requirement("SCORE-003")
@pytest.mark.parametrize(
    ("before", "own", "points", "limited"),
    [
        (0, 20, 40, False),
        (20, 20, 20, True),
        (0, 30, 60, False),
        (30, 10, 0, True),
        (30, 0, 0, False),
        (45, 5, 0, True),
    ],
)
def test_the_reading_sessions_of_one_day_share_the_limit(
    before: int, own: int, points: int, *, limited: bool
) -> None:
    found = score(done(minutes(own), before=before))

    assert found.parts == (Part("reading", points, limited),)


@pytest.mark.requirement("SCORE-003")
def test_the_points_of_the_day_so_far_are_rounded_down() -> None:
    twelve, five = 12, minutes(5)

    def earned(before: int, own: int) -> int:
        return reading_points(before, own, points=twelve, time=five)

    assert (earned(0, 2), earned(2, 3)) == (4, 8)
    assert earned(0, 3) == 7
    assert earned(0, 7) + earned(7, 11) + earned(18, 12) == 72


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize(
    ("right", "points"),
    [
        ((RIGHT, RIGHT, RIGHT, RIGHT, RIGHT), 5),
        ((RIGHT, WRONG, RIGHT, WRONG, RIGHT), 3),
        ((WRONG, WRONG, WRONG, RIGHT), 1),
    ],
)
def test_each_right_answer_earns_one_point(right: tuple[bool, ...], points: int) -> None:
    part = part_of(score(answered(of_both_kinds(), *right)), "right_answers")

    assert part == Part("right_answers", points)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize("right", [(), (WRONG, WRONG, WRONG)])
def test_wrong_and_open_answers_earn_nothing(right: tuple[bool, ...]) -> None:
    assert part_of(score(answered(of_both_kinds(), *right)), "right_answers") is None


@pytest.mark.requirement("SCORE-004")
@pytest.mark.parametrize(("summary", "part"), [(True, Part("summary", 15)), (False, None)])
def test_a_summary_earns_fifteen_points(*, summary: bool, part: Part | None) -> None:
    assert part_of(score(done(summary=summary)), "summary") == part


@pytest.mark.requirement("SCORE-004")
@pytest.mark.parametrize(
    ("asked", "right", "earns"),
    [
        (assessment(3), (RIGHT, RIGHT, RIGHT), False),
        (of_both_kinds(), (RIGHT, RIGHT, RIGHT, RIGHT), False),
        (of_both_kinds(), (RIGHT, RIGHT, RIGHT, RIGHT, RIGHT), True),
        (of_both_kinds(), (RIGHT, RIGHT, RIGHT, WRONG, WRONG), True),
        (one_inferential(), (RIGHT, RIGHT, RIGHT, WRONG), True),
    ],
    ids=["none", "one of two", "both right", "both wrong", "one asked"],
)
def test_the_inferential_questions_earn_five_points_once_each_is_answered(
    asked: Assessment, right: tuple[bool, ...], *, earns: bool
) -> None:
    part = part_of(score(answered(asked, *right)), "inferential_questions")

    assert part == (Part("inferential_questions", 5) if earns else None)


@pytest.mark.requirement("SCORE-004")
def test_practice_earns_beyond_the_limit_of_the_day() -> None:
    beyond = done(minutes(10), before=30, summary=True)

    found = score(answered(of_both_kinds(), RIGHT, RIGHT, RIGHT, RIGHT, RIGHT, of=beyond))

    assert found.parts == (
        Part("reading", 0, limited=True),
        Part("summary", 15),
        Part("inferential_questions", 5),
        Part("right_answers", 5),
    )


@pytest.mark.requirement("SCORE-004")
@pytest.mark.parametrize("looked", [True, False])
def test_looking_for_unknown_words_earns_five_points(*, looked: bool) -> None:
    found = score(replace(done(), looked_for_words=looked))

    assert part_of(found, "unknown_words") == (Part("unknown_words", 5) if looked else None)


def with_a_word_question() -> Assessment:
    asked = assessment(3)
    word = Question(QuestionId(UUID(int=3)), "What?", ("a", "b", "c"), 0, "quote", 1, "word")
    return replace(asked, questions=(*asked.questions, word))


@pytest.mark.requirement("QUIZ-007", "SCORE-001", "SCORE-004")
def test_a_word_question_changes_no_understanding_and_a_right_one_earns_a_point() -> None:
    asked = with_a_word_question()
    given = answered(asked, RIGHT, RIGHT, RIGHT, RIGHT)

    assert understanding(asked, answers(RIGHT, RIGHT, RIGHT, WRONG)) == 100
    assert part_of(score(given), "right_answers") == Part("right_answers", 4)


@pytest.mark.requirement("SCORE-004")
def test_each_practice_has_a_key_of_its_own() -> None:
    keys = [practice.key for practice in PRACTICES]

    assert len(set(keys)) == len(keys)


@pytest.mark.requirement("SCORE-002")
def test_a_score_is_the_sum_of_its_parts() -> None:
    written = done(minutes(20), summary=True)

    found = score(answered(of_both_kinds(), RIGHT, RIGHT, RIGHT, RIGHT, WRONG, of=written))

    assert [part.points for part in found.parts] == [40, 15, 5, 4]
    assert found.points == 64


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize(
    ("read", "parts"),
    [(timedelta(seconds=59), ()), (minutes(1), (Part("reading", 2),))],
)
def test_before_the_time_is_told_the_reading_shows_from_its_first_point(
    read: timedelta, parts: tuple[Part, ...]
) -> None:
    assert score(done(read, told=False)).parts == parts


@pytest.mark.requirement("SCORE-005")
def test_the_total_earned_is_the_sum_of_the_scores() -> None:
    assert total_earned([]) == 0
    assert total_earned([Score((Part("reading", 40),)), Score((Part("summary", 15),))]) == 55


@pytest.mark.requirement("SCORE-005")
@pytest.mark.parametrize(
    ("earned", "spent", "left"), [(0, 0, 0), (55, 0, 55), (55, 30, 25), (10, 30, 0)]
)
def test_the_balance_is_never_below_zero(earned: int, spent: int, left: int) -> None:
    assert balance(earned, spent) == left


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(
    ("tier", "ages"), [("starter", (0, 8)), ("explorer", (9, 11)), ("navigator", (12, None))]
)
def test_each_tier_has_its_ages(tier: Tier, ages: tuple[int, int | None]) -> None:
    assert ages_of(tier) == ages


def after_a_streak_day(of: Done) -> Done:
    """Each day earns the extra where it is the one that brings the day to a streak day."""
    return replace(
        of,
        days=tuple(
            replace(
                day,
                earns_streak=brings_to_streak_day(minutes(day.minutes_before), day.reading_time),
            )
            for day in of.days
        ),
    )


@pytest.mark.requirement("SCORE-007")
@pytest.mark.parametrize(
    ("before", "own", "earns"),
    [
        (0, 14, False),
        (0, 15, True),
        (0, 20, True),
        (10, 5, True),
        (14, 14, True),
        (28, 15, False),
    ],
)
def test_the_reading_session_that_makes_a_streak_day_earns_five_points(
    before: int, own: int, *, earns: bool
) -> None:
    found = score(after_a_streak_day(done(minutes(own), before=before)))

    assert part_of(found, "streak") == (Part("streak", 5) if earns else None)


@pytest.mark.requirement("SCORE-007")
def test_a_day_without_a_streak_day_before_it_earns_nothing_extra() -> None:
    assert part_of(score(done(minutes(20))), "streak") is None


@pytest.mark.requirement("SCORE-007")
def test_the_extra_of_a_streak_is_beyond_the_limit_of_the_day() -> None:
    found = score(after_a_streak_day(done(minutes(40))))

    assert found.parts == (Part("reading", 60, limited=True), Part("streak", 5))


@pytest.mark.requirement("SCORE-007")
@pytest.mark.requirement("SCORE-002")
def test_the_extra_of_a_streak_is_a_part_of_its_own_after_the_reading() -> None:
    written = after_a_streak_day(done(minutes(20), summary=True))

    found = score(answered(of_both_kinds(), RIGHT, RIGHT, RIGHT, RIGHT, WRONG, of=written))

    assert [(part.key, part.points) for part in found.parts] == [
        ("reading", 40),
        ("streak", 5),
        ("summary", 15),
        ("inferential_questions", 5),
        ("right_answers", 4),
    ]
    assert found.points == 69
