from dataclasses import dataclass, field
from typing import override

import pytest

from dogear_logs.lines import JsonLines, line_of
from dogear_worker.ports import LlmProvider, ProviderUnavailable, Scored
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.rubrics import Rubric
from dogear_worker.summary_assessment import assess_summary
from dogear_worker_contract.summary_assessment import SummaryAssessmentResponse

RUBRIC = Rubric(version="summary-test", instructions="Judge the summary.")
LOGGER = "dogear_worker.summary_assessment"
SUMMARY = "A fox outwits a crow."


@dataclass(slots=True)
class RecordingProvider(LlmProvider):
    answer: Scored | ProviderUnavailable
    received: list[tuple[str, str]] = field(default_factory=list)

    @override
    async def score(self, instructions: str, text: str) -> Scored | ProviderUnavailable:
        self.received.append((instructions, text))
        return self.answer


@pytest.mark.requirement("ASM-005")
async def test_an_assessment_names_the_model_and_the_rubric_that_produced_it() -> None:
    provider = RecordingProvider(Scored(score=70, model_id="model-a"))

    answer = await assess_summary(provider, RUBRIC, SUMMARY)

    assert answer == SummaryAssessmentResponse(
        score=70, model_id="model-a", rubric_version="summary-test"
    )


async def test_the_llm_provider_receives_the_instructions_of_the_rubric_and_the_summary() -> None:
    provider = RecordingProvider(Scored(score=70, model_id="model-a"))

    _ = await assess_summary(provider, RUBRIC, SUMMARY)

    assert provider.received == [("Judge the summary.", SUMMARY)]


@pytest.mark.requirement("ASM-006")
async def test_an_unavailable_llm_provider_gives_no_assessment() -> None:
    provider = RecordingProvider(ProviderUnavailable())

    answer = await assess_summary(provider, RUBRIC, SUMMARY)

    assert answer == ProviderUnavailable()


@pytest.mark.requirement("ASM-006")
@pytest.mark.parametrize(
    "unusable",
    [
        Scored(score=-1, model_id="model-a"),
        Scored(score=101, model_id="model-a"),
        Scored(score=70, model_id=""),
    ],
)
async def test_an_answer_outside_the_worker_contract_gives_no_assessment(
    unusable: Scored, caplog: pytest.LogCaptureFixture
) -> None:
    answer = await assess_summary(RecordingProvider(unusable), RUBRIC, SUMMARY)

    assert answer == ProviderUnavailable()
    (record,) = [record for record in caplog.records if record.name == LOGGER]
    assert line_of(record)["event"] == "llm_provider_answer_outside_contract"
    assert SUMMARY not in JsonLines().format(record)


async def test_the_fixed_provider_gives_every_summary_the_same_score() -> None:
    provider = FixedProvider()

    answers = [await provider.score("Judge the summary.", text) for text in (SUMMARY, "x")]

    assert answers[0] == answers[1]
    assert isinstance(answers[0], Scored)
