"""What the models returned to the attempts at one request.

Each class stands around a port and takes the raw answer of every attempt that
a model answered. It lies inside no time limit of the work that asks, so an
answer that came before the time ran out stays.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import override

from dogear_worker.ports import (
    BrokenOutput,
    CheckWritten,
    LlmProvider,
    LookedAgain,
    PageReader,
    PagesRead,
    ProviderUnavailable,
    QuestionsReworded,
    UnderlineFinder,
    WordsFound,
)
from dogear_worker.second_look_instructions import PagePlace
from dogear_worker_contract.assessment import AssessmentRequest
from dogear_worker_contract.raw_answer import RawAnswer


@dataclass(slots=True)
class RawAnswers:
    """The raw answers of the attempts at one request, in their order."""

    taken: list[RawAnswer] = field(default_factory=list)

    def take(self, raw: RawAnswer | None) -> None:
        if raw is not None:
            self.taken.append(raw)


@dataclass(frozen=True, slots=True)
class RecordingPageReader(PageReader):
    reader: PageReader
    raw_answers: RawAnswers

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        output = await self.reader.read_pages(content, media_type, language, broken)
        self.raw_answers.take(output.raw)
        return output

    # Without it the default of the port would switch the second look off here.
    @override
    async def look_again(
        self, content: bytes, media_type: str, place: PagePlace
    ) -> LookedAgain | BrokenOutput | ProviderUnavailable:
        output = await self.reader.look_again(content, media_type, place)
        self.raw_answers.take(output.raw)
        return output


@dataclass(frozen=True, slots=True)
class RecordingUnderlineFinder(UnderlineFinder):
    finder: UnderlineFinder
    raw_answers: RawAnswers

    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        output = await self.finder.find_underlines(content, media_type)
        self.raw_answers.take(output.raw)
        return output


@dataclass(frozen=True, slots=True)
class RecordingProvider(LlmProvider):
    provider: LlmProvider
    raw_answers: RawAnswers

    @override
    async def check(
        self, request: AssessmentRequest, instructions: str, material: str
    ) -> CheckWritten | BrokenOutput | ProviderUnavailable:
        output = await self.provider.check(request, instructions, material)
        self.raw_answers.take(output.raw)
        return output

    # Without it the default of the port would switch the rewording off here.
    @override
    async def reword(
        self, instructions: str, material: str
    ) -> QuestionsReworded | BrokenOutput | ProviderUnavailable:
        output = await self.provider.reword(instructions, material)
        self.raw_answers.take(output.raw)
        return output
