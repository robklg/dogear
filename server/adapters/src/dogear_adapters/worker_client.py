"""The assessment worker, reached over HTTP with the worker contract."""

import asyncio
import base64
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import LiteralString, Protocol, assert_never, override, runtime_checkable

import httpx
from pydantic import ValidationError

from dogear_application.ports import (
    Ages,
    AssessmentRequest,
    Assessor,
    AssessorRejection,
    CheckedBreak,
    HardWordFinder,
    HardWordRejection,
    Judgement,
    PageBreakChecker,
    PageBreakRejection,
    PageReader,
    PageReaderRejection,
    RawAnswer,
    RawAnswerModels,
    ReadPages,
    Recogniser,
    RecogniserRejection,
    Reteller,
    RetellerRejection,
    StoryNoteWriter,
    StoryRequest,
    StoryWriterRejection,
    UnderlineFinder,
    UnderlineRejection,
    WithRawAnswers,
    WrittenNotes,
)
from dogear_domain.assessment import Finding, QuestionDraft, QuestionKind, WordDraft
from dogear_domain.books import (
    Recognition,
    RecognitionRejection,
    SearchText,
    new_recognition,
)
from dogear_domain.language import Language
from dogear_domain.photo import Photo
from dogear_domain.reading import (
    CharacterNote,
    EventNote,
    NoteContent,
    OpenQuestionNote,
    PageText,
    ReadPage,
    Retelling,
)
from dogear_domain.rejection import Rejected
from dogear_logs import request_id
from dogear_logs.events import get_logger
from dogear_worker_contract.assessment import (
    ASSESSMENT_PATH,
    AskedQuestion,
    AssessmentResponse,
    DictionaryEntry,
    ExplainedWord,
    GeneralWord,
)
from dogear_worker_contract.assessment import AssessmentRequest as AssessmentMessage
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
from dogear_worker_contract.message import Message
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
)
from dogear_worker_contract.raw_answer import RawAnswer as RawAnswerMessage
from dogear_worker_contract.raw_answer import WithRawAnswers as WithRawAnswersMessage
from dogear_worker_contract.retelling import (
    RETELLING_PATH,
    RetellingRequest,
    RetellingResponse,
)
from dogear_worker_contract.story_notes import (
    STORY_NOTES_PATH,
    StoryCharacter,
    StoryEvent,
    StoryNotes,
    StoryNotesRequest,
    StoryNotesResponse,
    StoryQuestion,
)
from dogear_worker_contract.underlines import (
    UNDERLINES_PATH,
    UnderlinesRequest,
    UnderlinesResponse,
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


def refusal_with_raw_answers(response: httpx.Response) -> RefusedWithRawAnswers | None:
    """The refusal of a path that gives raw answers."""
    try:
        return RefusedWithRawAnswers.model_validate_json(response.content)
    except ValidationError:
        return None


def problem_of(response: httpx.Response) -> ProblemCode | None:
    """The code of the refusal, when the worker gave one."""
    refusal = refusal_with_raw_answers(response)
    if refusal is not None:
        return refusal.problem.code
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
class HttpAssessor(Assessor):
    """The client carries the base URL of the worker.

    The time limit holds for the whole question. The timeout of the client
    holds for each phase of it, such as connecting and reading.
    """

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def assess(self, request: AssessmentRequest) -> Judgement | Rejected[AssessorRejection]:
        sent = assessment_message(request)
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    ASSESSMENT_PATH,
                    content=sent.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = AssessmentResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return refused(error)
        except httpx.HTTPError as error:
            return unavailable("unreachable", error)
        except ValidationError as error:
            return unavailable("answer_outside_contract", error)
        return judgement_of(answer)


def assessment_message(request: AssessmentRequest) -> AssessmentMessage:
    story = request.story
    return AssessmentMessage(
        language=story.language,
        # A part that holds only a picture has no text.
        passage=[part for part in story.parts if part.strip()],
        earlier=[contract_notes(contents) for contents in story.earlier],
        absent_before=story.absent_before,
        summary=request.summary,
        own_language=request.own,
        youngest=request.youngest,
        oldest=request.oldest,
        basic_questions=request.basic_questions,
        inferential_questions=request.inferential_questions,
        words=list(request.words),
        general_words=list(request.general_words),
        dictionary=[DictionaryEntry(word=word, text=text) for word, text in request.dictionary],
    )


def judgement_of(answer: AssessmentResponse) -> Judgement:
    wrong = [
        Finding("misunderstanding", each.explanation, each.summary_quote, each.passage_quote)
        for each in answer.misunderstandings
    ]
    missing = [Finding("missing", each.what, "", each.passage_quote) for each in answer.missing]
    drafts = [
        *question_drafts(answer.basic_questions, "basic"),
        *question_drafts(answer.inferential_questions, "inferential"),
    ]
    return Judgement(
        wrong + missing,
        drafts,
        model=answer.model_id,
        rubric=answer.rubric_version,
        words=word_drafts(answer.words),
        general_words=general_drafts(answer.general_words),
    )


def general_drafts(written: Sequence[GeneralWord]) -> tuple[WordDraft, ...]:
    return tuple(
        WordDraft(
            each.word,
            each.explanation,
            QuestionDraft(each.question, tuple(each.options), each.answer, "", "word"),
        )
        for each in written
    )


def question_drafts(asked: Sequence[AskedQuestion], kind: QuestionKind) -> list[QuestionDraft]:
    return [
        QuestionDraft(each.question, tuple(each.options), each.answer, each.passage_quote, kind)
        for each in asked
    ]


def word_drafts(written: Sequence[ExplainedWord]) -> tuple[WordDraft, ...]:
    return tuple(
        WordDraft(
            each.word,
            each.explanation,
            QuestionDraft(
                each.question, tuple(each.options), each.answer, each.passage_quote, "word"
            ),
        )
        for each in written
    )


def hard_words_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[HardWordRejection]:
    """An outage of the hard word finder: the reader types their words."""
    logger.warning(
        "hard_word_finder_gave_no_answer",
        reason=reason,
        status=status,
        problem=problem,
        cause=error,
    )
    return Rejected("hard_words_unavailable")


def hard_word_finder_refused(error: httpx.HTTPStatusError) -> Rejected[HardWordRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error(
            "hard_word_finder_refused_request", status=status, problem=problem, cause=error
        )
        return Rejected("hard_words_unavailable")
    return hard_words_unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpHardWordFinder(HardWordFinder):
    """Asks the worker for hard words. A log line holds codes, never a text."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def find(
        self, language: Language, parts: Sequence[str], youngest: int, oldest: int | None
    ) -> Sequence[str] | Rejected[HardWordRejection]:
        request = HardWordsRequest(
            language=language,
            passage=[part for part in parts if part.strip()],
            youngest=youngest,
            oldest=oldest,
        )
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    HARD_WORDS_PATH,
                    content=request.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = HardWordsResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return hard_words_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return hard_word_finder_refused(error)
        except httpx.HTTPError as error:
            return hard_words_unavailable("unreachable", error)
        except ValidationError as error:
            return hard_words_unavailable("answer_outside_contract", error)
        return answer.words


def underlines_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[UnderlineRejection]:
    """An outage of the underline finder: the photo is stored without underlines."""
    logger.warning(
        "underline_finder_gave_no_answer",
        reason=reason,
        status=status,
        problem=problem,
        cause=error,
    )
    return Rejected("underlines_unavailable")


def underline_finder_refused(error: httpx.HTTPStatusError) -> Rejected[UnderlineRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error(
            "underline_finder_refused_request", status=status, problem=problem, cause=error
        )
        return Rejected("underlines_unavailable")
    return underlines_unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpUnderlineFinder(UnderlineFinder):
    """Has the underlines of a photo read through the worker. A log line holds codes only."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def find(self, photo: Photo) -> Sequence[str] | Rejected[UnderlineRejection]:
        request = underlines_message(photo)
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    UNDERLINES_PATH,
                    content=request.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = UnderlinesResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return underlines_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return underline_finder_refused(error)
        except httpx.HTTPError as error:
            return underlines_unavailable("unreachable", error)
        except ValidationError as error:
            return underlines_unavailable("answer_outside_contract", error)
        return answer.words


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
        request = page_reading_message(photo, language)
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
        return pages_of(answer)


def page_reading_message(photo: Photo, language: Language) -> PageReadingRequest:
    return PageReadingRequest(
        photo=base64.b64encode(photo.content).decode("ascii"),
        media_type=photo.media_type,
        language=language,
    )


def underlines_message(photo: Photo) -> UnderlinesRequest:
    return UnderlinesRequest(
        photo=base64.b64encode(photo.content).decode("ascii"), media_type=photo.media_type
    )


def pages_of(answer: PageReadingResponse) -> ReadPages:
    pages = [
        ReadPage(
            number=page.number,
            text=page.text,
            framing=page.framing,
            legibility=page.legibility,
            orientation=page.orientation,
        )
        for page in answer.pages
    ]
    return ReadPages(pages=pages, model=answer.model_id)


def page_break_checker_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[PageBreakRejection]:
    """An outage of the page break checker: the page numbers alone decide."""
    logger.warning(
        "page_break_checker_gave_no_answer",
        reason=reason,
        status=status,
        problem=problem,
        cause=error,
    )
    return Rejected("page_break_checker_unavailable")


def page_break_checker_refused(error: httpx.HTTPStatusError) -> Rejected[PageBreakRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error(
            "page_break_checker_refused_request", status=status, problem=problem, cause=error
        )
        return Rejected("page_break_checker_unavailable")
    return page_break_checker_unavailable("status", error, status, problem)


@dataclass(frozen=True, slots=True)
class HttpPageBreakChecker(PageBreakChecker):
    """Checks a page break through the worker. A log line holds codes, never a text."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def check(
        self, language: Language, first: PageText, second: PageText
    ) -> CheckedBreak | Rejected[PageBreakRejection]:
        request = PageBreakRequest(language=language, first=first, second=second)
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    PAGE_BREAK_PATH,
                    content=request.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = PageBreakResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return page_break_checker_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return page_break_checker_refused(error)
        except httpx.HTTPError as error:
            return page_break_checker_unavailable("unreachable", error)
        except ValidationError as error:
            return page_break_checker_unavailable("answer_outside_contract", error)
        return CheckedBreak(
            answer=answer.answer, model=answer.model_id, instructions=answer.instructions_version
        )


def story_note_writer_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[StoryWriterRejection]:
    """An outage of the story note writer: the core server asks again later."""
    logger.warning(
        "story_note_writer_gave_no_answer",
        reason=reason,
        status=status,
        problem=problem,
        cause=error,
    )
    return Rejected("story_note_writer_unavailable")


def story_note_writer_refused(error: httpx.HTTPStatusError) -> Rejected[StoryWriterRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error(
            "story_note_writer_refused_request", status=status, problem=problem, cause=error
        )
        return Rejected("story_note_writer_unavailable")
    return story_note_writer_unavailable("status", error, status, problem)


def contract_notes(contents: Sequence[NoteContent]) -> StoryNotes:
    """The notes of one reading session as the worker contract holds them."""
    events: list[StoryEvent] = []
    characters: list[StoryCharacter] = []
    questions: list[StoryQuestion] = []
    for content in contents:
        match content:
            case EventNote():
                event = StoryEvent(what=content.what, why=content.why, quote=content.quote)
                events.append(event)
            case CharacterNote():
                character = StoryCharacter(who=content.who, what=content.what, quote=content.quote)
                characters.append(character)
            case OpenQuestionNote():
                questions.append(StoryQuestion(question=content.question, quote=content.quote))
            case _:
                assert_never(content)
    return StoryNotes(events=events, characters=characters, open_questions=questions)


def note_contents(notes: StoryNotes) -> Sequence[NoteContent]:
    return [
        *(EventNote(what=each.what, why=each.why, quote=each.quote) for each in notes.events),
        *(
            CharacterNote(who=each.who, what=each.what, quote=each.quote)
            for each in notes.characters
        ),
        *(
            OpenQuestionNote(question=each.question, quote=each.quote)
            for each in notes.open_questions
        ),
    ]


@dataclass(frozen=True, slots=True)
class HttpStoryNoteWriter(StoryNoteWriter):
    """Writes story notes through the worker. A log line holds codes, never a text."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def write(self, request: StoryRequest) -> WrittenNotes | Rejected[StoryWriterRejection]:
        sent = StoryNotesRequest(
            language=request.language,
            passage=list(request.parts),
            earlier=[contract_notes(contents) for contents in request.earlier],
            absent_before=request.absent_before,
        )
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    STORY_NOTES_PATH,
                    content=sent.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = StoryNotesResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return story_note_writer_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return story_note_writer_refused(error)
        except httpx.HTTPError as error:
            return story_note_writer_unavailable("unreachable", error)
        except ValidationError as error:
            return story_note_writer_unavailable("answer_outside_contract", error)
        return WrittenNotes(
            notes=note_contents(answer.notes),
            model=answer.model_id,
            instructions=answer.instructions_version,
        )


@dataclass(frozen=True, slots=True)
class HttpReteller(Reteller):
    """Has notes retold through the worker. A log line holds codes, never a text."""

    client: httpx.AsyncClient
    time_limit: timedelta

    @override
    async def retell(
        self, language: Language, notes: Sequence[NoteContent], ages: Ages | None = None
    ) -> Retelling | Rejected[RetellerRejection]:
        youngest, oldest = (None, None) if ages is None else ages
        sent = RetellingRequest(
            language=language, notes=contract_notes(notes), youngest=youngest, oldest=oldest
        )
        try:
            async with asyncio.timeout(self.time_limit.total_seconds()):
                response = await self.client.post(
                    RETELLING_PATH,
                    content=sent.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            answer = RetellingResponse.model_validate_json(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return reteller_unavailable("timeout", error)
        except httpx.HTTPStatusError as error:
            return reteller_refused(error)
        except httpx.HTTPError as error:
            return reteller_unavailable("unreachable", error)
        except ValidationError as error:
            return reteller_unavailable("answer_outside_contract", error)
        return Retelling(language, answer.text, answer.model_id, answer.instructions_version)


def reteller_unavailable(
    reason: LiteralString,
    error: BaseException,
    status: int | None = None,
    problem: ProblemCode | None = None,
) -> Rejected[RetellerRejection]:
    """An outage of the reteller: the next request for the retelling asks again."""
    logger.warning(
        "reteller_gave_no_answer", reason=reason, status=status, problem=problem, cause=error
    )
    return Rejected("retelling_unavailable")


def reteller_refused(error: httpx.HTTPStatusError) -> Rejected[RetellerRejection]:
    status = error.response.status_code
    problem = problem_of(error.response)
    if BAD_REQUEST <= status < INTERNAL_SERVER_ERROR:
        # The core server sent a request outside the worker contract: a defect.
        logger.error("reteller_refused_request", status=status, problem=problem, cause=error)
        return Rejected("retelling_unavailable")
    return reteller_unavailable("status", error, status, problem)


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


@runtime_checkable
class Unavailable[Code: str](Protocol):
    """Writes the log line of an outage and gives its rejection."""

    def __call__(self, reason: LiteralString, error: BaseException) -> Rejected[Code]: ...


def raw_answers_of(sent: Sequence[RawAnswerMessage]) -> tuple[RawAnswer, ...]:
    return tuple(
        RawAnswer(each.text, each.stop_reason, each.model_id, each.instructions_version)
        for each in sent
    )


@dataclass(frozen=True, slots=True)
class RawPath[Answer: Message, Code: str]:
    """A path that gives raw answers, and how its answer and its refusals are read."""

    path: str
    parse: Callable[[bytes], WithRawAnswersMessage[Answer]]
    unavailable: Unavailable[Code]
    refused: Callable[[httpx.HTTPStatusError], Rejected[Code]]


PAGE_READINGS_RAW = RawPath(
    PAGE_READING_RAW_PATH,
    WithRawAnswersMessage[PageReadingResponse].model_validate_json,
    page_reader_unavailable,
    page_reader_refused,
)
UNDERLINES_RAW = RawPath(
    UNDERLINES_RAW_PATH,
    WithRawAnswersMessage[UnderlinesResponse].model_validate_json,
    underlines_unavailable,
    underline_finder_refused,
)
ASSESSMENTS_RAW = RawPath(
    ASSESSMENT_RAW_PATH,
    WithRawAnswersMessage[AssessmentResponse].model_validate_json,
    unavailable,
    refused,
)


@dataclass(frozen=True, slots=True)
class HttpRawAnswerModels(RawAnswerModels):
    """Asks the worker on the paths that give raw answers. A log line holds codes only."""

    client: httpx.AsyncClient
    page_time_limit: timedelta
    underline_time_limit: timedelta
    assessment_time_limit: timedelta

    async def ask[Answer: Message, Code: str](
        self, to: RawPath[Answer, Code], sent: Message, time_limit: timedelta
    ) -> WithRawAnswers[Answer | Rejected[Code]]:
        try:
            async with asyncio.timeout(time_limit.total_seconds()):
                response = await self.client.post(
                    to.path,
                    content=sent.model_dump_json(),
                    headers={"content-type": "application/json", **request_id.header()},
                )
            given = to.parse(response.raise_for_status().content)
        except (TimeoutError, httpx.TimeoutException) as error:
            return WithRawAnswers(to.unavailable("timeout", error))
        except httpx.HTTPStatusError as error:
            refusal = refusal_with_raw_answers(error.response)
            raw = () if refusal is None else raw_answers_of(refusal.raw_answers)
            return WithRawAnswers(to.refused(error), raw)
        except httpx.HTTPError as error:
            return WithRawAnswers(to.unavailable("unreachable", error))
        except ValidationError as error:
            return WithRawAnswers(to.unavailable("answer_outside_contract", error))
        return WithRawAnswers(given.answer, raw_answers_of(given.raw_answers))

    @override
    async def read_pages(
        self, photo: Photo, language: Language
    ) -> WithRawAnswers[ReadPages | Rejected[PageReaderRejection]]:
        sent = page_reading_message(photo, language)
        found = await self.ask(PAGE_READINGS_RAW, sent, self.page_time_limit)
        answer = found.answer
        pages = answer if isinstance(answer, Rejected) else pages_of(answer)
        return WithRawAnswers(pages, found.raw_answers)

    @override
    async def find_underlines(
        self, photo: Photo
    ) -> WithRawAnswers[Sequence[str] | Rejected[UnderlineRejection]]:
        sent = underlines_message(photo)
        found = await self.ask(UNDERLINES_RAW, sent, self.underline_time_limit)
        answer = found.answer
        words = answer if isinstance(answer, Rejected) else answer.words
        return WithRawAnswers(words, found.raw_answers)

    @override
    async def assess(
        self, request: AssessmentRequest
    ) -> WithRawAnswers[Judgement | Rejected[AssessorRejection]]:
        sent = assessment_message(request)
        found = await self.ask(ASSESSMENTS_RAW, sent, self.assessment_time_limit)
        answer = found.answer
        judgement = answer if isinstance(answer, Rejected) else judgement_of(answer)
        return WithRawAnswers(judgement, found.raw_answers)
