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
    three_questions=False,
)

type Output = CheckWritten | BrokenOutput | ProviderUnavailable


def question(*, answer: int = 0) -> Question:
    return Question(
        question="Who sat?", options=("a", "b", "c"), answer=answer, passage_quote="The fox"
    )


def written(findings: int, *questions: Question) -> CheckWritten:
    missing = (Missing(what="The river.", passage_quote="the river"),) * findings
    return CheckWritten(
        Check(misunderstandings=(), missing=missing, questions=questions), "model-a"
    )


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
    assert (answer.model_id, answer.rubric_version) == ("model-a", "assessment-1")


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
    request = REQUEST.model_copy(update={"summary": None, "three_questions": True})
    provider = ScriptedProvider([written(2, question(), question(), question())])

    answer = await assess(provider, request)

    assert isinstance(answer, AssessmentResponse)
    assert (answer.missing, len(answer.questions)) == ([], 3)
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
@pytest.mark.parametrize(
    ("three", "findings", "questions"),
    [(True, 0, 3), (True, 2, 3), (False, 0, 0), (False, 1, 1), (False, 3, 3), (False, 5, 3)],
)
async def test_the_answer_holds_as_many_questions_as_are_asked(
    *, three: bool, findings: int, questions: int
) -> None:
    request = REQUEST.model_copy(update={"three_questions": three})
    provider = ScriptedProvider([written(findings, *[question()] * questions)])

    answer = await assess(provider, request)

    assert isinstance(answer, AssessmentResponse)
    assert len(answer.questions) == questions


@pytest.mark.requirement("QUIZ-004")
@pytest.mark.parametrize(
    "broken",
    [
        written(1),
        written(0, question()),
        written(1, question(answer=3)),
        BrokenOutput(("output: max_tokens",)),
    ],
)
async def test_a_broken_answer_is_asked_again_with_the_rules_that_it_broke(
    broken: CheckWritten | BrokenOutput,
) -> None:
    provider = ScriptedProvider([broken, written(1, question())])

    answer = await assess(provider, REQUEST)

    assert isinstance(answer, AssessmentResponse)
    assert "broke these rules" in provider.received[1][0]


@pytest.mark.requirement("QUIZ-004")
async def test_an_answer_that_is_broken_twice_gives_no_assessment(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = ScriptedProvider([written(1), written(1)])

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


@pytest.mark.parametrize("three", [True, False])
async def test_the_fixed_provider_answers_within_the_rules(*, three: bool) -> None:
    request = REQUEST.model_copy(update={"three_questions": three})

    answer = await assess(FixedProvider(), request)

    assert isinstance(answer, AssessmentResponse)
    assert len(answer.questions) == 3
    assert fixed_check(request).questions[0].passage_quote == "The fox sat by"
