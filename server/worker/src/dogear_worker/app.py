"""The composition root of the assessment worker, and its endpoint."""

import base64
import binascii
import os
from collections.abc import Mapping
from dataclasses import dataclass

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from dogear_logs.requests import RequestLog
from dogear_worker.assessment import assess
from dogear_worker.hard_word_instructions import DEFAULT_MODEL as DEFAULT_HARD_WORD_MODEL
from dogear_worker.hard_words import find_hard_words
from dogear_worker.page_break_instructions import DEFAULT_MODEL as DEFAULT_PAGE_BREAK_MODEL
from dogear_worker.page_breaks import check_page_break
from dogear_worker.page_reading import read_pages
from dogear_worker.ports import (
    HardWordFinder,
    LlmProvider,
    NoteWriter,
    PageBreakChecker,
    PageReader,
    ProviderUnavailable,
    Recogniser,
    Reteller,
    UnderlineFinder,
)
from dogear_worker.providers.anthropic_assessor import AnthropicAssessor
from dogear_worker.providers.anthropic_hard_word_finder import AnthropicHardWordFinder
from dogear_worker.providers.anthropic_note_writer import AnthropicNoteWriter
from dogear_worker.providers.anthropic_page_break_checker import AnthropicPageBreakChecker
from dogear_worker.providers.anthropic_page_reader import (
    DEFAULT_PAGE_MODEL,
    AnthropicPageReader,
)
from dogear_worker.providers.anthropic_recogniser import (
    DEFAULT_PHOTO_MODEL,
    DEFAULT_TEXT_MODEL,
    AnthropicRecogniser,
)
from dogear_worker.providers.anthropic_reteller import AnthropicReteller
from dogear_worker.providers.anthropic_underline_finder import AnthropicUnderlineFinder
from dogear_worker.providers.fixed import FixedProvider
from dogear_worker.providers.fixed_hard_word_finder import FixedHardWordFinder
from dogear_worker.providers.fixed_note_writer import FixedNoteWriter
from dogear_worker.providers.fixed_page_break_checker import FixedPageBreakChecker
from dogear_worker.providers.fixed_page_reader import FixedPageReader
from dogear_worker.providers.fixed_recogniser import FixedRecogniser
from dogear_worker.providers.fixed_reteller import FixedReteller
from dogear_worker.providers.fixed_underline_finder import FixedUnderlineFinder
from dogear_worker.providers.no_hard_word_finder import NoHardWordFinder
from dogear_worker.providers.no_note_writer import NoNoteWriter
from dogear_worker.providers.no_page_break_checker import NoPageBreakChecker
from dogear_worker.providers.no_page_reader import NoPageReader
from dogear_worker.providers.no_recogniser import NoRecogniser
from dogear_worker.providers.no_reteller import NoReteller
from dogear_worker.providers.no_underline_finder import NoUnderlineFinder
from dogear_worker.raw_answers import (
    RawAnswers,
    RecordingPageReader,
    RecordingProvider,
    RecordingUnderlineFinder,
)
from dogear_worker.recognition import recognise_photo, recognise_text
from dogear_worker.retelling import retell
from dogear_worker.retelling_instructions import DEFAULT_MODEL as DEFAULT_RETELLING_MODEL
from dogear_worker.rubrics import DEFAULT_MODEL as DEFAULT_ASSESSMENT_MODEL
from dogear_worker.story_note_instructions import DEFAULT_MODEL as DEFAULT_STORY_NOTE_MODEL
from dogear_worker.story_notes import write_story_notes
from dogear_worker.underline_instructions import DEFAULT_MODEL as DEFAULT_UNDERLINE_MODEL
from dogear_worker.underlines import find_underlines
from dogear_worker_contract.assessment import (
    ASSESSMENT_PATH,
    AssessmentRequest,
    AssessmentResponse,
)
from dogear_worker_contract.book_recognition import (
    PHOTO_RECOGNITION_PATH,
    TEXT_RECOGNITION_PATH,
    PhotoRecognitionRequest,
    RecognitionResponse,
    TextRecognitionRequest,
)
from dogear_worker_contract.hard_words import (
    HARD_WORDS_PATH,
    HardWordsRequest,
    HardWordsResponse,
)
from dogear_worker_contract.page_break import (
    PAGE_BREAK_PATH,
    PageBreakRequest,
    PageBreakResponse,
)
from dogear_worker_contract.page_reading import (
    PAGE_READING_PATH,
    PageReadingRequest,
    PageReadingResponse,
)
from dogear_worker_contract.problem import Problem, ProblemCode
from dogear_worker_contract.raw_answer import (
    ASSESSMENT_RAW_PATH,
    PAGE_READING_RAW_PATH,
    UNDERLINES_RAW_PATH,
    RefusedWithRawAnswers,
    WithRawAnswers,
)
from dogear_worker_contract.retelling import (
    RETELLING_PATH,
    RetellingRequest,
    RetellingResponse,
)
from dogear_worker_contract.story_notes import (
    STORY_NOTES_PATH,
    StoryNotesRequest,
    StoryNotesResponse,
)
from dogear_worker_contract.underlines import (
    UNDERLINES_PATH,
    UnderlinesRequest,
    UnderlinesResponse,
)

LLM_PROVIDER_VARIABLE = "DOGEAR_LLM_PROVIDER"
ASSESSMENT_MODEL_VARIABLE = "DOGEAR_ASSESSMENT_MODEL"
RECOGNISER_VARIABLE = "DOGEAR_RECOGNISER"
PHOTO_MODEL_VARIABLE = "DOGEAR_PHOTO_MODEL"
TEXT_MODEL_VARIABLE = "DOGEAR_TEXT_MODEL"
PAGE_READER_VARIABLE = "DOGEAR_PAGE_READER"
PAGE_MODEL_VARIABLE = "DOGEAR_PAGE_MODEL"
PAGE_BREAK_MODEL_VARIABLE = "DOGEAR_PAGE_BREAK_MODEL"
STORY_NOTE_MODEL_VARIABLE = "DOGEAR_STORY_NOTE_MODEL"
RETELLING_MODEL_VARIABLE = "DOGEAR_RETELLING_MODEL"
HARD_WORD_MODEL_VARIABLE = "DOGEAR_HARD_WORD_MODEL"
UNDERLINE_MODEL_VARIABLE = "DOGEAR_UNDERLINE_MODEL"
ANTHROPIC_KEY_VARIABLE = "ANTHROPIC_API_KEY"
SERVICE_UNAVAILABLE = 503
NOT_FOUND = 404
METHOD_NOT_ALLOWED = 405
UNPROCESSABLE = 422


def problem(status: int, code: ProblemCode, headers: Mapping[str, str] | None = None) -> Response:
    """A refusal: a status and a code, never text."""
    body = Problem(code=code).model_dump(mode="json")
    return JSONResponse(body, status_code=status, headers=headers)


def unavailable_with_raw_answers(code: ProblemCode, raw_answers: RawAnswers) -> Response:
    """A refusal for want of a usable answer, with what the model returned to each attempt."""
    refusal = RefusedWithRawAnswers(problem=Problem(code=code), raw_answers=raw_answers.taken)
    return JSONResponse(refusal.model_dump(mode="json"), status_code=SERVICE_UNAVAILABLE)


class ConfigurationError(Exception):
    """The environment of the worker process does not say how to run it."""


@dataclass(frozen=True, slots=True)
class Assessments:
    provider: LlmProvider

    async def assess(self, request: AssessmentRequest) -> AssessmentResponse | Response:
        answer = await assess(self.provider, request)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "llm_provider_unavailable")
        return answer

    async def assess_with_raw_answers(
        self, request: AssessmentRequest
    ) -> WithRawAnswers[AssessmentResponse] | Response:
        raw_answers = RawAnswers()
        answer = await assess(RecordingProvider(self.provider, raw_answers), request)
        if isinstance(answer, ProviderUnavailable):
            return unavailable_with_raw_answers("llm_provider_unavailable", raw_answers)
        return WithRawAnswers[AssessmentResponse](answer=answer, raw_answers=raw_answers.taken)


@dataclass(frozen=True, slots=True)
class BookRecognitions:
    recogniser: Recogniser

    async def recognise_photo(
        self, request: PhotoRecognitionRequest
    ) -> RecognitionResponse | Response:
        try:
            content = base64.b64decode(request.photo, validate=True)
        except binascii.Error:
            return problem(UNPROCESSABLE, "request_malformed")
        answer = await recognise_photo(self.recogniser, content, request.media_type)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "recogniser_unavailable")
        return answer

    async def recognise_text(
        self, request: TextRecognitionRequest
    ) -> RecognitionResponse | Response:
        answer = await recognise_text(self.recogniser, request.text)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "recogniser_unavailable")
        return answer


@dataclass(frozen=True, slots=True)
class PageReadings:
    reader: PageReader

    async def read(self, request: PageReadingRequest) -> PageReadingResponse | Response:
        try:
            content = base64.b64decode(request.photo, validate=True)
        except binascii.Error:
            return problem(UNPROCESSABLE, "request_malformed")
        answer = await read_pages(self.reader, content, request.media_type, request.language)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "page_reader_unavailable")
        return answer

    async def read_with_raw_answers(
        self, request: PageReadingRequest
    ) -> WithRawAnswers[PageReadingResponse] | Response:
        try:
            content = base64.b64decode(request.photo, validate=True)
        except binascii.Error:
            return problem(UNPROCESSABLE, "request_malformed")
        raw_answers = RawAnswers()
        reader = RecordingPageReader(self.reader, raw_answers)
        answer = await read_pages(reader, content, request.media_type, request.language)
        if isinstance(answer, ProviderUnavailable):
            return unavailable_with_raw_answers("page_reader_unavailable", raw_answers)
        return WithRawAnswers[PageReadingResponse](answer=answer, raw_answers=raw_answers.taken)


@dataclass(frozen=True, slots=True)
class PageBreakChecks:
    checker: PageBreakChecker

    async def check(self, request: PageBreakRequest) -> PageBreakResponse | Response:
        answer = await check_page_break(self.checker, request)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "page_break_checker_unavailable")
        return answer


@dataclass(frozen=True, slots=True)
class StoryNoteWritings:
    writer: NoteWriter

    async def write(self, request: StoryNotesRequest) -> StoryNotesResponse | Response:
        answer = await write_story_notes(self.writer, request)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "story_note_writer_unavailable")
        return answer


@dataclass(frozen=True, slots=True)
class Retellings:
    reteller: Reteller

    async def retell(self, request: RetellingRequest) -> RetellingResponse | Response:
        answer = await retell(self.reteller, request)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "reteller_unavailable")
        return answer


@dataclass(frozen=True, slots=True)
class WordFindings:
    hard_word_finder: HardWordFinder
    underline_finder: UnderlineFinder

    async def hard_words(self, request: HardWordsRequest) -> HardWordsResponse | Response:
        answer = await find_hard_words(self.hard_word_finder, request)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "hard_word_finder_unavailable")
        return answer

    async def underlined(self, request: UnderlinesRequest) -> UnderlinesResponse | Response:
        try:
            content = base64.b64decode(request.photo, validate=True)
        except binascii.Error:
            return problem(UNPROCESSABLE, "request_malformed")
        answer = await find_underlines(self.underline_finder, content, request.media_type)
        if isinstance(answer, ProviderUnavailable):
            return problem(SERVICE_UNAVAILABLE, "underline_finder_unavailable")
        return answer

    async def underlined_with_raw_answers(
        self, request: UnderlinesRequest
    ) -> WithRawAnswers[UnderlinesResponse] | Response:
        try:
            content = base64.b64decode(request.photo, validate=True)
        except binascii.Error:
            return problem(UNPROCESSABLE, "request_malformed")
        raw_answers = RawAnswers()
        finder = RecordingUnderlineFinder(self.underline_finder, raw_answers)
        answer = await find_underlines(finder, content, request.media_type)
        if isinstance(answer, ProviderUnavailable):
            return unavailable_with_raw_answers("underline_finder_unavailable", raw_answers)
        return WithRawAnswers[UnderlinesResponse](answer=answer, raw_answers=raw_answers.taken)


async def malformed_request(_request: Request, _error: Exception) -> Response:
    return problem(UNPROCESSABLE, "request_malformed")


async def refused_request(_request: Request, error: Exception) -> Response:
    """A refusal by the web framework gets a code, as the refusals of the worker do."""
    if not isinstance(error, HTTPException):
        raise error
    match error.status_code:
        case 404:
            return problem(NOT_FOUND, "path_unknown")
        case 405:
            return problem(METHOD_NOT_ALLOWED, "method_unsupported", error.headers)
        case _:
            return problem(error.status_code, "request_malformed", error.headers)


def build_app(
    provider: LlmProvider,
    recogniser: Recogniser,
    page_reader: PageReader | None = None,
    note_writer: NoteWriter | None = None,
    page_break_checker: PageBreakChecker | None = None,
) -> FastAPI:
    app = FastAPI(
        openapi_url=None,
        exception_handlers={
            RequestValidationError: malformed_request,
            HTTPException: refused_request,
        },
    )
    assessments = Assessments(provider)
    app.add_api_route(
        ASSESSMENT_PATH,
        assessments.assess,
        methods=["POST"],
        response_model=AssessmentResponse,
    )
    app.add_api_route(
        ASSESSMENT_RAW_PATH,
        assessments.assess_with_raw_answers,
        methods=["POST"],
        response_model=WithRawAnswers[AssessmentResponse],
    )
    recognitions = BookRecognitions(recogniser)
    app.add_api_route(
        PHOTO_RECOGNITION_PATH,
        recognitions.recognise_photo,
        methods=["POST"],
        response_model=RecognitionResponse,
    )
    app.add_api_route(
        TEXT_RECOGNITION_PATH,
        recognitions.recognise_text,
        methods=["POST"],
        response_model=RecognitionResponse,
    )
    page_readings = PageReadings(page_reader or NoPageReader())
    app.add_api_route(
        PAGE_READING_PATH,
        page_readings.read,
        methods=["POST"],
        response_model=PageReadingResponse,
    )
    app.add_api_route(
        PAGE_READING_RAW_PATH,
        page_readings.read_with_raw_answers,
        methods=["POST"],
        response_model=WithRawAnswers[PageReadingResponse],
    )
    app.add_api_route(
        PAGE_BREAK_PATH,
        PageBreakChecks(page_break_checker or NoPageBreakChecker()).check,
        methods=["POST"],
        response_model=PageBreakResponse,
    )
    app.add_api_route(
        STORY_NOTES_PATH,
        StoryNoteWritings(note_writer or NoNoteWriter()).write,
        methods=["POST"],
        response_model=StoryNotesResponse,
    )
    # Only the core server calls the worker, so the worker takes over its ID.
    app.add_middleware(RequestLog, accepts_request_id=True)
    return app


def add_retellings(app: FastAPI, reteller: Reteller) -> FastAPI:
    app.add_api_route(
        RETELLING_PATH,
        Retellings(reteller).retell,
        methods=["POST"],
        response_model=RetellingResponse,
    )
    return app


def add_word_finders(
    app: FastAPI, hard_words: HardWordFinder, underlines: UnderlineFinder
) -> FastAPI:
    finders = WordFindings(hard_words, underlines)
    app.add_api_route(
        HARD_WORDS_PATH,
        finders.hard_words,
        methods=["POST"],
        response_model=HardWordsResponse,
    )
    app.add_api_route(
        UNDERLINES_PATH,
        finders.underlined,
        methods=["POST"],
        response_model=UnderlinesResponse,
    )
    app.add_api_route(
        UNDERLINES_RAW_PATH,
        finders.underlined_with_raw_answers,
        methods=["POST"],
        response_model=WithRawAnswers[UnderlinesResponse],
    )
    return app


def hard_word_finder_from(environment: Mapping[str, str]) -> HardWordFinder:
    """Hard words are words of pages that are read, so one setting chooses both."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedHardWordFinder()
        case "none":
            return NoHardWordFinder()
        case "anthropic":
            return AnthropicHardWordFinder(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(HARD_WORD_MODEL_VARIABLE) or DEFAULT_HARD_WORD_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def underline_finder_from(environment: Mapping[str, str]) -> UnderlineFinder:
    """Underlines lie on the photos of pages that are read, so one setting chooses both."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedUnderlineFinder()
        case "none":
            return NoUnderlineFinder()
        case "anthropic":
            return AnthropicUnderlineFinder(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(UNDERLINE_MODEL_VARIABLE) or DEFAULT_UNDERLINE_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def provider_from(environment: Mapping[str, str]) -> LlmProvider:
    """A worker runs the fixed provider only where its configuration asks for it."""
    name = environment.get(LLM_PROVIDER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedProvider()
        case "anthropic":
            return AnthropicAssessor(
                api_key=anthropic_key(environment, LLM_PROVIDER_VARIABLE),
                model=environment.get(ASSESSMENT_MODEL_VARIABLE) or DEFAULT_ASSESSMENT_MODEL,
            )
        case _:
            raise ConfigurationError(
                f"{LLM_PROVIDER_VARIABLE} names no known LLM provider: {name!r}"
            )


def anthropic_key(environment: Mapping[str, str], asked_by: str) -> str:
    key = environment.get(ANTHROPIC_KEY_VARIABLE, "")
    if not key:
        raise ConfigurationError(f"{asked_by} is anthropic, and {ANTHROPIC_KEY_VARIABLE} is empty")
    return key


def recogniser_from(environment: Mapping[str, str]) -> Recogniser:
    """A worker reaches Anthropic only where its configuration asks for it."""
    name = environment.get(RECOGNISER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedRecogniser()
        case "none":
            return NoRecogniser()
        case "anthropic":
            return AnthropicRecogniser(
                api_key=anthropic_key(environment, RECOGNISER_VARIABLE),
                photo_model=environment.get(PHOTO_MODEL_VARIABLE) or DEFAULT_PHOTO_MODEL,
                text_model=environment.get(TEXT_MODEL_VARIABLE) or DEFAULT_TEXT_MODEL,
            )
        case _:
            raise ConfigurationError(f"{RECOGNISER_VARIABLE} names no known recogniser: {name!r}")


def page_reader_from(environment: Mapping[str, str]) -> PageReader:
    """A photo of pages leaves the instance only as its configuration asks."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedPageReader()
        case "none":
            return NoPageReader()
        case "anthropic":
            return AnthropicPageReader(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(PAGE_MODEL_VARIABLE) or DEFAULT_PAGE_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def note_writer_from(environment: Mapping[str, str]) -> NoteWriter:
    """Story notes follow from the pages that are read, so one setting chooses both."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedNoteWriter()
        case "none":
            return NoNoteWriter()
        case "anthropic":
            return AnthropicNoteWriter(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(STORY_NOTE_MODEL_VARIABLE) or DEFAULT_STORY_NOTE_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def reteller_from(environment: Mapping[str, str]) -> Reteller:
    """Retellings follow from the pages that are read, so one setting chooses both."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedReteller()
        case "none":
            return NoReteller()
        case "anthropic":
            return AnthropicReteller(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(RETELLING_MODEL_VARIABLE) or DEFAULT_RETELLING_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def page_break_checker_from(environment: Mapping[str, str]) -> PageBreakChecker:
    """Page breaks lie between pages that are read, so one setting chooses both."""
    name = environment.get(PAGE_READER_VARIABLE, "")
    match name:
        case "fixed":
            return FixedPageBreakChecker()
        case "none":
            return NoPageBreakChecker()
        case "anthropic":
            return AnthropicPageBreakChecker(
                api_key=anthropic_key(environment, PAGE_READER_VARIABLE),
                model=environment.get(PAGE_BREAK_MODEL_VARIABLE) or DEFAULT_PAGE_BREAK_MODEL,
            )
        case _:
            raise ConfigurationError(f"{PAGE_READER_VARIABLE} names no known page reader: {name!r}")


def create_app() -> FastAPI:
    """The application that the worker process runs."""
    app = build_app(
        provider_from(os.environ),
        recogniser_from(os.environ),
        page_reader_from(os.environ),
        note_writer_from(os.environ),
        page_break_checker_from(os.environ),
    )
    app = add_retellings(app, reteller_from(os.environ))
    return add_word_finders(
        app, hard_word_finder_from(os.environ), underline_finder_from(os.environ)
    )
