from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from dogear_derived.score import Score, score, understanding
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


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize(
    ("minutes", "understood", "stars"),
    [
        (20, 100, 6),
        (20, 67, 5),
        (20, None, 4),
        (3, 33, 1),
        (20, 60, 5),
        (20, 59, 4),
        (20, 80, 6),
        (20, 79, 5),
    ],
)
def test_stars_count_the_time_and_add_for_understanding(
    minutes: int, understood: int | None, stars: int
) -> None:
    given = score(timedelta(minutes=minutes), "explorer", understood, photographed=True)

    assert given == Score("stars", stars, understood)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize(("seconds", "stars"), [(0, 1), (299, 1), (300, 1), (599, 1), (600, 2)])
def test_a_star_takes_five_full_minutes_and_there_is_at_least_one(seconds: int, stars: int) -> None:
    given = score(timedelta(seconds=seconds), "starter", None, photographed=True)

    assert given.amount == stars


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize("understood", [None, 100])
def test_without_photos_there_is_one_star(understood: int | None) -> None:
    given = score(timedelta(minutes=40), "explorer", understood, photographed=False)

    assert given == Score("stars", 1, understood)


@pytest.mark.requirement("SCORE-002")
@pytest.mark.parametrize(("photographed", "points"), [(True, 60), (False, 10)])
def test_the_highest_tier_gets_ten_points_for_each_star(*, photographed: bool, points: int) -> None:
    given = score(timedelta(minutes=20), "navigator", 100, photographed=photographed)

    assert given == Score("points", points, 100)


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(
    ("tier", "ages"), [("starter", (0, 8)), ("explorer", (9, 11)), ("navigator", (12, None))]
)
def test_each_tier_has_its_ages(tier: Tier, ages: tuple[int, int | None]) -> None:
    assert ages_of(tier) == ages
