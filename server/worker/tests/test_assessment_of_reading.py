import asyncio
from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.assessment import assess
from dogear_worker.check_format import Check, Missing, Question
from dogear_worker.ports import BrokenOutput, CheckWritten, LlmProvider, ProviderUnavailable
from dogear_worker.providers.fixed import FixedProvider, fixed_check
from dogear_worker.rubrics import ages_of
from dogear_worker_contract.assessment import AssessmentRequest, AssessmentResponse

LOGGER = "dogear_worker.assessment"
SUMMARY = "A fox sits."
REQUEST = AssessmentRequest(
    language="en",
    passage=["The fox sat by the river."],
    earlier=[],
    absent_before=False,
    summary=SUMMARY,
    own_language="nl",
    youngest=12,
    oldest=None,
    basic_questions=3,
    inferential_questions=2,
)

type Output = CheckWritten | BrokenOutput | ProviderUnavailable


def question(*, answer: int = 0) -> Question:
    return Question(
        question="Who sat?", options=("a", "b", "c"), answer=answer, passage_quote="The fox"
    )


def written(findings: int = 0, *, basic: int = 3, inferential: int = 2) -> CheckWritten:
    missing = (Missing(what="The river.", passage_quote="the river"),) * findings
    check = Check(
        misunderstandings=(),
        missing=missing,
        basic_questions=(question(),) * basic,
        inferential_questions=(question(),) * inferential,
    )
    return CheckWritten(check, "model-a")


def numbers(answer: AssessmentResponse) -> tuple[int, int]:
    return len(answer.basic_questions), len(answer.inferential_questions)


@dataclass(slots=True)
class ScriptedProvider(LlmProvider):
    outputs: list[Output]
    received: list[tuple[str, str]] = field(default_factory=list)

    @override
    async def check(self, request: AssessmentRequest, instructions: str, material: str) -> Output:
        self.received.append((instructions, material))
        return self.outputs.pop(0)


class SlowProvider(LlmProvider):
    @override
    async def check(self, request: AssessmentRequest, instructions: str, material: str) -> Output:
        await asyncio.sleep(60)
        return ProviderUnavailable()


@pytest.mark.requirement("ASM-005")
async def test_an_assessment_names_the_model_and_the_rubric_that_produced_it() -> None:
    answer = await assess(ScriptedProvider([written(0)]), REQUEST)

    assert isinstance(answer, AssessmentResponse)
    assert (answer.model_id, answer.rubric_version) == ("model-a", "assessment-3")


async def test_the_model_reads_the_passage_the_summary_and_who_the_questions_are_for() -> None:
    provider = ScriptedProvider([written(0)])

    _ = await assess(provider, REQUEST)

    ((instructions, material),) = provider.received
    assert "The fox sat by the river." in material
    assert f"<summary>\n{SUMMARY}\n</summary>" in material
    assert "Dutch" in instructions
    assert "of 12 years or older" in instructions
    assert "pages of the book are missing" not in instructions


async def test_absent_pages_are_told() -> None:
    provider = ScriptedProvider([written(0)])

    _ = await assess(provider, REQUEST.model_copy(update={"absent_before": True}))

    assert "pages of the book are missing" in provider.received[0][0]


async def test_without_a_summary_there_is_nothing_wrong_or_left_out() -> None:
    request = REQUEST.model_copy(update={"summary": None})
    provider = ScriptedProvider([written(2)])

    answer = await assess(provider, request)

    assert isinstance(answer, AssessmentResponse)
    assert (answer.missing, numbers(answer)) == ([], (3, 2))
    assert "<summary>" not in provider.received[0][1]


@pytest.mark.parametrize(
    ("youngest", "oldest", "ages"),
    [
        (0, 8, "of 8 years or younger"),
        (9, 11, "of 9 to 11 years"),
        (12, None, "of 12 years or older"),
    ],
)
def test_the_ages_are_said_in_words(youngest: int, oldest: int | None, ages: str) -> None:
    assert ages_of(youngest, oldest) == ages


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(("basic", "inferential"), [(3, 0), (3, 2)])
async def test_the_answer_holds_as_many_questions_of_each_kind_as_are_asked(
    basic: int, inferential: int
) -> None:
    update = {"basic_questions": basic, "inferential_questions": inferential}
    request = REQUEST.model_copy(update=update)
    provider = ScriptedProvider([written(basic=basic, inferential=inferential)])

    answer = await assess(provider, request)

    assert isinstance(answer, AssessmentResponse)
    assert numbers(answer) == (basic, inferential)


@pytest.mark.requirement("QUIZ-003")
@pytest.mark.parametrize(("basic", "inferential"), [(3, 0), (0, 2)])
async def test_a_list_that_was_not_asked_for_is_emptied(basic: int, inferential: int) -> None:
    update = {"basic_questions": basic, "inferential_questions": inferential}
    provider = ScriptedProvider([written(basic=3, inferential=2)])

    answer = await assess(provider, REQUEST.model_copy(update=update))

    assert isinstance(answer, AssessmentResponse)
    assert numbers(answer) == (basic, inferential)


async def test_the_model_is_told_the_number_of_each_kind() -> None:
    provider = ScriptedProvider([written()])

    _ = await assess(provider, REQUEST)

    instructions = provider.received[0][0]
    assert "basic_questions, write exactly 3 questions" in instructions
    assert "inferential_questions, write exactly 2 questions" in instructions


async def test_a_kind_that_is_not_asked_is_to_be_left_empty() -> None:
    provider = ScriptedProvider([written()])

    _ = await assess(provider, REQUEST.model_copy(update={"inferential_questions": 0}))

    assert "Leave inferential_questions empty." in provider.received[0][0]


@pytest.mark.requirement("QUIZ-004")
@pytest.mark.parametrize(
    "broken",
    [
        written(basic=2),
        written(basic=4),
        written(inferential=1),
        written(inferential=3),
        BrokenOutput(("output: max_tokens",)),
    ],
    ids=["basic_few", "basic_many", "inferential_few", "inferential_many", "output"],
)
async def test_a_broken_answer_is_asked_again_with_the_rules_that_it_broke(
    broken: CheckWritten | BrokenOutput,
) -> None:
    provider = ScriptedProvider([broken, written()])

    answer = await assess(provider, REQUEST)

    assert isinstance(answer, AssessmentResponse)
    assert "broke these rules" in provider.received[1][0]


@pytest.mark.requirement("QUIZ-004")
async def test_an_answer_that_is_broken_twice_gives_no_assessment(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = ScriptedProvider([written(basic=2), written(basic=2)])

    answer = await assess(provider, REQUEST)

    assert answer == ProviderUnavailable()
    assert provider.outputs == []
    lines = [JsonLines().format(each) for each in caplog.records if each.name == LOGGER]
    assert lines
    assert all(SUMMARY not in line and "river" not in line for line in lines)


@pytest.mark.requirement("ASM-006")
async def test_an_unavailable_llm_provider_gives_no_assessment() -> None:
    provider = ScriptedProvider([ProviderUnavailable()])

    assert await assess(provider, REQUEST) == ProviderUnavailable()


@pytest.mark.requirement("QUIZ-004")
async def test_a_provider_out_of_time_gives_no_assessment() -> None:
    answer = await assess(SlowProvider(), REQUEST, time_limit=0.01)

    assert answer == ProviderUnavailable()


@pytest.mark.parametrize("inferential", [0, 1, 2])
@pytest.mark.parametrize("summary", [SUMMARY, None])
async def test_the_fixed_provider_answers_within_the_rules(
    summary: str | None, inferential: int
) -> None:
    update = {"summary": summary, "inferential_questions": inferential}
    request = REQUEST.model_copy(update=update)

    answer = await assess(FixedProvider(), request)

    assert isinstance(answer, AssessmentResponse)
    assert numbers(answer) == (3, inferential)
    check = fixed_check(request)
    assert check.basic_questions[0].passage_quote == "The fox sat by"
    assert bool(check.missing) == (summary is not None)


async def test_the_fixed_provider_puts_the_right_option_of_an_inferential_question_first() -> None:
    check = fixed_check(REQUEST)

    assert [each.options[each.answer] for each in check.inferential_questions] == [
        "For a reason in the text",
        "As the text shows",
    ]
