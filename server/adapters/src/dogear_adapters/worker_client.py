"""The assessment worker, reached over HTTP with the worker contract."""

import asyncio
import base64
from dataclasses import dataclass
from datetime import timedelta
from typing import LiteralString, override

import httpx
from pydantic import ValidationError

from dogear_application.ports import (
    AssessorRejection,
    Judgement,
    PageReader,
    PageReaderRejection,
    ReadPages,
    Recogniser,
    RecogniserRejection,
    SummaryAssessor,
)
from dogear_domain.books import (
    Recognition,
    RecognitionRejection,
    SearchText,
    new_recognition,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import ReadPage, SummaryText
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.events import get_logger
from dogear_worker_contract.book_recognition import (
    PHOTO_RECOGNITION_PATH,
    TEXT_RECOGNITION_PATH,
    PhotoRecognitionRequest,
    RecognitionResponse,
    TextRecognitionRequest,
)
from dogear_worker_contract.page_reading import (
    PAGE_READING_PATH,
    PageReadingRequest,
    PageReadingResponse,
)
from dogear_worker_contract.problem import Problem, ProblemCode
from dogear_worker_contract.summary_assessment import (
    SUMMARY_ASSESSMENT_PATH,
    SummaryAssessmentRequest,
    SummaryAssessmentResponse,
)

logger = get_logger(__name__)

# A status from here up to the server errors says that the request was wrong.
BAD_REQUEST = 400
INTERNAL_SERVER_ERROR = 500


def unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[AssessorRejection]:
    """An outage of the worker: the core server asks again later."""
    logger.warning(
        "assessment_worker_gave_no_answer",
        reason=reason,
        status=status,
        problem=problem,
        cause=error,
    )
    return Rejected("assessor_unavailable")


def problem_of(response: httpx.Response) -> ProblemCode | None:
    """The code of the refusal, when the worker gave one."""
    try:
        return Problem.model_validate_json(response.content).code
    except ValidationError:
        return None


def refused(error: httpx.HTTPStatusError) -> Rejected[AssessorRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error(
            "assessment_worker_refused_request", status=status, problem=problem, cause=error
        )
        return Rejected("assessor_unavailable")
    return unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpSummaryAssessor(SummaryAssessor):
    """The client carries the base URL of the worker.

    The time limit holds for the whole question. The timeout of the client
    holds for each phase of it, such as connecting and reading.
    """

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def assess(self, text: SummaryText) -> Judgement | Rejected[AssessorRejection]:
        request = SummaryAssessmentRequest(summary=text)
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    SUMMARY_ASSESSMENT_PATH,
                    content=request.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = SummaryAssessmentResponse.model_validate_json(
                response.raise_for_status().content
            )
        except (TimeoutError, httpx.TimeoutException) as error:
            return unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return refused(error)
        except httpx.HTTPError as error:
            return unavailable("unreachable", error)
        except ValidationError as error:
            return unavailable("answer_outside_contract", error)
        return Judgement(score=answer.score, model=answer.model_id, rubric=answer.rubric_version)


def page_reader_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[PageReaderRejection]:
    """An outage of the page reader: the reader sends the photo again."""
    logger.warning(
        "page_reader_gave_no_answer", reason=reason, status=status, problem=problem, cause=error
    )
    return Rejected("page_reading_unavailable")


def page_reader_refused(error: httpx.HTTPStatusError) -> Rejected[PageReaderRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error("page_reader_refused_request", status=status, problem=problem, cause=error)
        return Rejected("page_reading_unavailable")
    return page_reader_unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpPageReader(PageReader):
    """Reads pages through the worker. A log line holds codes, never a photo or a text."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def read(
        self, photo: Photo, language: Language
    ) -> ReadPages | Rejected[PageReaderRejection]:
        request = PageReadingRequest(
            photo=base64.b64encode(photo.content).decode("ascii"),
            media_type=photo.media_type,
            language=language,
        )
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    PAGE_READING_PATH,
                    content=request.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = PageReadingResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return page_reader_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return page_reader_refused(error)
        except httpx.HTTPError as error:
            return page_reader_unavailable("unreachable", error)
        except ValidationError as error:
            return page_reader_unavailable("answer_outside_contract", error)
        pages = [
            ReadPage(
                number=page.number,
                text=page.text,
                framing=page.framing,
                legibility=page.legibility,
            )
            for page in answer.pages
        ]
        return ReadPages(pages=pages, model=answer.model_id)


def recogniser_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[RecogniserRejection]:
    """An outage of the recogniser: the person tries again."""
    logger.warning(
        "recogniser_gave_no_answer", reason=reason, status=status, problem=problem, cause=error
    )
    return Rejected("book_recognition_unavailable")


def recogniser_refused(error: httpx.HTTPStatusError) -> Rejected[RecogniserRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error("recogniser_refused_request", status=status, problem=problem, cause=error)
        return Rejected("book_recognition_unavailable")
    return recogniser_unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpRecogniser(Recogniser):
    """Reads a book through the worker. A log line holds codes, never the photo or the text."""

    client: httpx.AsyncClient
    photo_time_limit: timedelta
    text_time_limit: timedelta

    @override
    async def read_photo(
        self, photo: Photo
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        request = PhotoRecognitionRequest(
            photo=base64.b64encode(photo.content).decode("ascii"), media_type=photo.media_type
        )
        return await self.ask(
            PHOTO_RECOGNITION_PATH, request.model_dump_json(), self.photo_time_limit
        )

    @override
    async def read_text(
        self, text: SearchText
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        request = TextRecognitionRequest(text=text)
        return await self.ask(
            TEXT_RECOGNITION_PATH, request.model_dump_json(), self.text_time_limit
        )

    async def ask(
        self, path: str, content: str, time_limit: timedelta
    ) -> Recognition | Rejected[RecogniserRejection | RecognitionRejection]:
        try:
            async with asyncio.timeout(time_limit.total_seconds()):
                response = await self.client.post(
                    path,
                    content=content,
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = RecognitionResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return recogniser_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return recogniser_refused(error)
        except httpx.HTTPError as error:
            return recogniser_unavailable("unreachable", error)
        except ValidationError as error:
            return recogniser_unavailable("answer_outside_contract", error)
        return new_recognition(
            answer.title, answer.author, answer.isbn, answer.language, answer.translator
        )
