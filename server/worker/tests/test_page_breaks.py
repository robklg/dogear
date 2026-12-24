"""The check of a page break in the worker, between the contract and a model."""

import asyncio
from typing import override

import pytest

from dogear_logs.lines import JsonLines
from dogear_worker.page_break_instructions import PAGE_BREAK, VERSION
from dogear_worker.page_breaks import check_page_break
from dogear_worker.ports import BreakChecked, BrokenOutput, PageBreakChecker, ProviderUnavailable
from dogear_worker_contract.page_break import PageBreakRequest, PageBreakResponse

REQUEST = PageBreakRequest(language="en", first="The fox saw a", second="secret cheese.")
RUNS_ON = BreakChecked(answer="runs_on", model_id="model-served")
BROKEN = BrokenOutput(("output: max_tokens",))

type Output = BreakChecked | BrokenOutput | ProviderUnavailable


class Scripted(PageBreakChecker):
    def __init__(self, *answers: Output, wait: float = 0.0) -> None:
        self.answers: list[Output] = list(answers)
        self.asked: list[tuple[str, str]] = []
        self.wait: float = wait

    @override
    async def check_break(self, instructions: str, material: str) -> Output:
        self.asked.append((instructions, material))
        await asyncio.sleep(self.wait)
        return self.answers.pop(0)


@pytest.mark.requirement("SCAN-040")
async def test_the_answer_names_the_model_and_the_version_of_the_instructions() -> None:
    checker = Scripted(RUNS_ON)

    answer = await check_page_break(checker, REQUEST)

    assert answer == PageBreakResponse(
        answer="runs_on", model_id="model-served", instructions_version=VERSION
    )
    ((instructions, material),) = checker.asked
    assert instructions == PAGE_BREAK.format(book="English")
    assert material == (
        "<first_page>\nThe fox saw a\n</first_page>\n\n"
        "<second_page>\nsecret cheese.\n</second_page>"
    )


@pytest.mark.requirement("SCAN-040")
async def test_a_broken_answer_is_asked_again_once_with_the_rules_that_it_broke(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repaired = Scripted(BROKEN, RUNS_ON)
    hopeless = Scripted(BROKEN, BROKEN, RUNS_ON)

    assert isinstance(await check_page_break(repaired, REQUEST), PageBreakResponse)
    assert "output: max_tokens" in repaired.asked[1][0]
    assert await check_page_break(hopeless, REQUEST) == ProviderUnavailable()
    assert len(hopeless.asked) == 2
    assert all("secret" not in JsonLines().format(record) for record in caplog.records)


@pytest.mark.requirement("SCAN-040")
async def test_an_outage_and_a_late_answer_are_unavailable() -> None:
    outage = Scripted(ProviderUnavailable(), RUNS_ON)
    late = Scripted(RUNS_ON, wait=5.0)

    assert await check_page_break(outage, REQUEST) == ProviderUnavailable()
    assert len(outage.asked) == 1
    assert await check_page_break(late, REQUEST, time_limit=0.01) == ProviderUnavailable()
