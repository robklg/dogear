import pytest

from dogear_domain.rejection import Rejected
from dogear_domain.skills import SKILLS, Skill, goals_of, parse_goals, skill_named


@pytest.mark.requirement("ACC-009")
@pytest.mark.parametrize(
    "goals",
    [
        ("comprehension",),
        ("vocabulary", "reading_speed"),
        ("vocabulary", "comprehension", "reading_speed"),
    ],
    ids=["one", "two", "all"],
)
def test_one_or_more_skills_are_taken_as_goals(goals: tuple[Skill, ...]) -> None:
    assert parse_goals(goals) == goals


@pytest.mark.requirement("ACC-009")
def test_an_empty_choice_of_goals_is_refused() -> None:
    assert parse_goals([]) == Rejected("goals_empty")


@pytest.mark.requirement("ACC-009")
def test_a_repeated_skill_counts_once() -> None:
    assert parse_goals(["comprehension", "comprehension"]) == ("comprehension",)


@pytest.mark.requirement("ACC-009")
def test_the_order_in_which_skills_are_given_does_not_matter() -> None:
    assert parse_goals(["reading_speed", "vocabulary"]) == ("vocabulary", "reading_speed")
    assert goals_of(reversed(SKILLS)) == SKILLS


@pytest.mark.requirement("SES-014")
def test_a_start_can_have_no_goals() -> None:
    assert goals_of([]) == ()


@pytest.mark.requirement("ACC-009")
@pytest.mark.parametrize("skill", SKILLS)
def test_a_skill_is_found_by_its_name(skill: Skill) -> None:
    assert skill_named(skill) == skill


def test_an_unknown_name_names_no_skill() -> None:
    assert skill_named("spelling") is None
