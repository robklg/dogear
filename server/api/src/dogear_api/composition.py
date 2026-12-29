"""The composition root: the one place where ports get their adapters."""

import asyncio
import contextlib
import os
import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.exceptions import HTTPException

from dogear_adapters import wiktionary
from dogear_adapters.fallback_catalogue import FallbackCatalogue
from dogear_adapters.fixed_dictionary import FixedDictionary
from dogear_adapters.google_books import GoogleBooksCatalogue
from dogear_adapters.no_catalogue import NoCatalogue
from dogear_adapters.open_library import OpenLibraryCatalogue, new_client
from dogear_adapters.passwords import Argon2Hasher
from dogear_adapters.postgres.migrate import DATABASE_URL_VARIABLE
from dogear_adapters.postgres.storage import PostgresDatabase, create_engine
from dogear_adapters.recent_covers import RecentCovers
from dogear_adapters.system import SecretTokens, SystemClock, TimeOrderedIdentifiers
from dogear_adapters.worker_client import (
    HttpAssessor,
    HttpHardWordFinder,
    HttpPageBreakChecker,
    HttpPageReader,
    HttpRawAnswerModels,
    HttpRecogniser,
    HttpReteller,
    HttpStoryNoteWriter,
    HttpUnderlineFinder,
)
from dogear_api import server
from dogear_api.background import BackgroundWork, run_background_work
from dogear_api.photo_upload import PhotoUpload
from dogear_api.services.accounts import Accounts, SignInCookie
from dogear_api.services.authorize import Authorizer
from dogear_api.services.books import Books
from dogear_api.services.household import Household
from dogear_api.services.problems import UNAUTHORIZED, UNPROCESSABLE, ProblemCode
from dogear_api.services.reading import ReadingSessions
from dogear_api.services.system import System
from dogear_application.accounts import AccountUseCases
from dogear_application.assessment import ATTEMPT_TIME_LIMIT, AssessmentUseCases
from dogear_application.bookmarks import BookmarkUseCases
from dogear_application.books import BookUseCases
from dogear_application.challenges import ChallengeUseCases
from dogear_application.kept import KeptUseCases, RetentionPeriod
from dogear_application.ports import (
    Assessor,
    Catalogue,
    Clock,
    Database,
    Dictionary,
    HardWordFinder,
    Identifiers,
    PageBreakChecker,
    PageReader,
    PasswordHasher,
    RawAnswerModels,
    Recogniser,
    Reteller,
    StoryNoteWriter,
    Tokens,
    UnderlineFinder,
)
from dogear_application.reading import HouseholdReadingSessionUseCases, ReadingUseCases
from dogear_application.rewards import RewardUseCases, ThemeUseCases
from dogear_application.statistics import HouseholdReadingUseCases, StatisticsUseCases
from dogear_application.story_notes import ATTEMPT_TIME_LIMIT as STORY_NOTE_TIME_LIMIT
from dogear_application.story_notes import StoryNoteUseCases
from dogear_application.system import SystemUseCases
from dogear_application.words import WordUseCases
from dogear_logs.requests import RequestLog

API_PREFIX = "/api"
WORKER_URL_VARIABLE = "DOGEAR_WORKER_URL"
# The time the worker has to read a photo or a search text, from the person's tap to the answer.
PHOTO_TIME_LIMIT = timedelta(seconds=20)
TEXT_TIME_LIMIT = timedelta(seconds=8)
# The time the worker has to read the pages on a photo.
PAGE_TIME_LIMIT = timedelta(seconds=50)
# The time the worker has to check a page break. A photo waits for two rounds of them at most.
PAGE_BREAK_TIME_LIMIT = timedelta(seconds=8)
# The worker ends its attempts at 40 seconds. Nobody waits on a screen for this answer.
RETELLING_TIME_LIMIT = timedelta(seconds=45)
# The time the worker has to name the hard words of a passage. A reader waits for them.
HARD_WORD_TIME_LIMIT = timedelta(seconds=15)
# The time the worker has to read the underlines of a photo. A photo waits for them.
UNDERLINE_TIME_LIMIT = timedelta(seconds=20)
# Names the book catalogue: `open_library`, or `none` for an instance that sends no search anywhere.
BOOK_CATALOGUE_VARIABLE = "DOGEAR_BOOK_CATALOGUE"
# Names the catalogue that answers where the book catalogue finds nothing:
# `google_books`, or `none`. Google Books needs the key of the instance.
FALLBACK_CATALOGUE_VARIABLE = "DOGEAR_FALLBACK_CATALOGUE"
GOOGLE_BOOKS_KEY_VARIABLE = "GOOGLE_BOOKS_API_KEY"
# Set for a local instance that is served without TLS.
INSECURE_COOKIE_VARIABLE = "DOGEAR_INSECURE_COOKIE"
BAD_REQUEST = 400
# Names the dictionary that unknown words are looked up in: `wiktionary`, `fixed` for a local run
# that asks nobody, or `none`. Without a value the instance has none.
DICTIONARY_VARIABLE = "DOGEAR_DICTIONARY"
# A way to reach whoever runs the instance, which the dictionary asks its clients to send.
DICTIONARY_CONTACT_VARIABLE = "DOGEAR_DICTIONARY_CONTACT"
# What a header can carry inside parentheses: printable ASCII without a parenthesis.
CONTACT = re.compile(r"[ -'*-~]{0,200}")
# Says whether the instance keeps photos of pages and raw answers, and for how long: `on`, or a
# number of days. Without a value it keeps none.
KEEP_PHOTOS_VARIABLE = "DOGEAR_KEEP_PHOTOS"
DEFAULT_RETENTION_DAYS = 7
# What is kept is evidence for a complaint and no archive.
MOST_RETENTION_DAYS = 30
DAYS = re.compile(r"[1-9][0-9]?")
# PostgreSQL stores no U+0000 in text. In JSON the character is the escape
# \u0000 after an even number of backslashes.
NULL_CHARACTER = re.compile(rb"(?<!\\)(?:\\\\)*\\u0000")


class ConfigurationError(Exception):
    """The environment of the core server does not say how to run it."""


type Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


@dataclass(frozen=True, slots=True)
class Keeping:
    """An instance with a retention period: how long, and whom it asks for the raw answers."""

    retention: RetentionPeriod
    raw_models: RawAnswerModels


@dataclass(frozen=True, slots=True)
class Wiring:
    """An adapter for every port. The use cases follow from it."""

    database: Database
    assessor: Assessor
    recogniser: Recogniser
    page_reader: PageReader
    page_break_checker: PageBreakChecker
    story_note_writer: StoryNoteWriter
    reteller: Reteller
    hard_word_finder: HardWordFinder
    underline_finder: UnderlineFinder
    catalogue: Catalogue
    hasher: PasswordHasher
    tokens: Tokens
    identifiers: Identifiers
    clock: Clock
    # None: the instance keeps no photo and no raw answer.
    keeping: Keeping | None = None
    # None: no unknown word is looked up.
    dictionary: Dictionary | None = None

    @property
    def raw_models(self) -> RawAnswerModels | None:
        return None if self.keeping is None else self.keeping.raw_models

    @property
    def retention(self) -> RetentionPeriod | None:
        return None if self.keeping is None else self.keeping.retention

    @property
    def kept(self) -> KeptUseCases:
        return KeptUseCases(
            database=self.database,
            clock=self.clock,
            retention=self.retention,
            dictionary=self.dictionary,
        )

    @property
    def accounts(self) -> AccountUseCases:
        return AccountUseCases(
            database=self.database,
            hasher=self.hasher,
            tokens=self.tokens,
            identifiers=self.identifiers,
            clock=self.clock,
        )

    @property
    def books(self) -> BookUseCases:
        return BookUseCases(
            database=self.database,
            identifiers=self.identifiers,
            clock=self.clock,
            catalogue=self.catalogue,
            recogniser=self.recogniser,
        )

    @property
    def reading(self) -> ReadingUseCases:
        return ReadingUseCases(
            database=self.database,
            identifiers=self.identifiers,
            clock=self.clock,
            page_reader=self.page_reader,
            page_break_checker=self.page_break_checker,
            underline_finder=self.underline_finder,
            raw_models=self.raw_models,
        )

    @property
    def words(self) -> WordUseCases:
        return WordUseCases(database=self.database, finder=self.hard_word_finder, clock=self.clock)

    @property
    def bookmarks(self) -> BookmarkUseCases:
        return BookmarkUseCases(database=self.database, reteller=self.reteller)

    @property
    def statistics(self) -> StatisticsUseCases:
        return StatisticsUseCases(database=self.database)

    @property
    def household_reading(self) -> HouseholdReadingUseCases:
        return HouseholdReadingUseCases(database=self.database)

    @property
    def household_reading_sessions(self) -> HouseholdReadingSessionUseCases:
        return HouseholdReadingSessionUseCases(database=self.database)

    @property
    def rewards(self) -> RewardUseCases:
        return RewardUseCases(database=self.database)

    @property
    def themes(self) -> ThemeUseCases:
        return ThemeUseCases(database=self.database, clock=self.clock)

    @property
    def challenges(self) -> ChallengeUseCases:
        return ChallengeUseCases(
            database=self.database, clock=self.clock, identifiers=self.identifiers
        )

    @property
    def story_notes(self) -> StoryNoteUseCases:
        return StoryNoteUseCases(
            database=self.database, writer=self.story_note_writer, clock=self.clock
        )

    @property
    def assessment(self) -> AssessmentUseCases:
        return AssessmentUseCases(
            database=self.database,
            assessor=self.assessor,
            identifiers=self.identifiers,
            clock=self.clock,
            raw_models=self.raw_models,
            dictionary=self.dictionary,
        )


def problem(
    status: int, code: ProblemCode, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"code": code}, status_code=status, headers=headers)


async def malformed_request(_request: Request, _error: Exception) -> Response:
    return problem(UNPROCESSABLE, "request_malformed")


async def refused_request(_request: Request, error: Exception) -> Response:
    """A refusal by the web framework gets a code, as every other refusal does.

    Without a valid sign-in the code says so. Any other refusal, such as an
    unknown path, keeps its status: the HTTP contract does not describe the
    request.
    """
    if not isinstance(error, HTTPException):
        raise error
    if error.status_code == UNAUTHORIZED:
        return problem(UNAUTHORIZED, "not_signed_in")
    if error.status_code == BAD_REQUEST:
        # FastAPI answers 400 to a body that it cannot parse.
        return problem(UNPROCESSABLE, "request_malformed")
    return problem(error.status_code, "request_malformed", error.headers)


async def refuse_null_characters(
    request: Request, handle: Callable[[Request], Awaitable[Response]]
) -> Response:
    if NULL_CHARACTER.search(await request.body()):
        return problem(UNPROCESSABLE, "request_malformed")
    return await handle(request)


def build_app(
    wiring: Wiring,
    *,
    secure_cookie: bool = True,
    lifespan: Lifespan | None = None,
    background: BackgroundWork | None = None,
) -> FastAPI:
    accounts = wiring.accounts
    app = server.create_app(
        system=System(SystemUseCases(wiring.database), background or BackgroundWork()),
        accounts=Accounts(
            accounts,
            wiring.themes,
            SignInCookie(secure=secure_cookie),
            None if wiring.retention is None else wiring.retention.days,
        ),
        household=Household(wiring.household_reading, wiring.household_reading_sessions),
        books=Books(wiring.books),
        reading=ReadingSessions(
            wiring.reading,
            wiring.bookmarks,
            wiring.statistics,
            wiring.rewards,
            wiring.words,
            wiring.challenges,
        ),
        authorize=Authorizer(accounts),
        prefix=API_PREFIX,
        lifespan=lifespan,
        exception_handlers={
            RequestValidationError: malformed_request,
            HTTPException: refused_request,
        },
    )
    _ = app.middleware("http")(refuse_null_characters)
    app.add_middleware(PhotoUpload, prefix=API_PREFIX)
    # Added last, so it is the outermost: it sees every answer and every fault.
    app.add_middleware(RequestLog)
    return app


@dataclass(frozen=True, slots=True)
class Production:
    """The adapters of a running instance, and what they hold open."""

    wiring: Wiring
    engine: AsyncEngine
    worker: httpx.AsyncClient
    # The client of the catalogue, when the catalogue is reached over HTTP.
    catalogue_client: httpx.AsyncClient | None
    # The client of the dictionary, when the dictionary is reached over HTTP.
    dictionary_client: httpx.AsyncClient | None

    async def close(self) -> None:
        await self.worker.aclose()
        for client in (self.catalogue_client, self.dictionary_client):
            if client is not None:
                await client.aclose()
        await self.engine.dispose()


def fallback_from(
    environment: Mapping[str, str],
) -> Callable[[httpx.AsyncClient], Catalogue] | None:
    """How to make the catalogue for a search that the book catalogue leaves empty, or none."""
    name = environment.get(FALLBACK_CATALOGUE_VARIABLE, "")
    match name:
        case "google_books":
            key = environment.get(GOOGLE_BOOKS_KEY_VARIABLE, "")
            if not key:
                raise ConfigurationError(
                    f"{FALLBACK_CATALOGUE_VARIABLE} is google_books, "
                    f"and {GOOGLE_BOOKS_KEY_VARIABLE} is empty"
                )
            return lambda client: GoogleBooksCatalogue(client, key=key)
        case "none":
            return None
        case _:
            raise ConfigurationError(
                f"{FALLBACK_CATALOGUE_VARIABLE} names no known fallback catalogue: {name!r}"
            )


def catalogue_from(
    environment: Mapping[str, str],
) -> tuple[Catalogue, httpx.AsyncClient | None]:
    """A core server sends a search out of the instance only where its configuration asks for it."""
    fallback = fallback_from(environment)
    name = environment.get(BOOK_CATALOGUE_VARIABLE, "")
    match name:
        case "open_library":
            client = new_client()
            primary = OpenLibraryCatalogue(client)
            chosen = primary if fallback is None else FallbackCatalogue(primary, fallback(client))
            return RecentCovers(chosen), client
        case "none":
            return NoCatalogue(), None
        case _:
            raise ConfigurationError(
                f"{BOOK_CATALOGUE_VARIABLE} names no known book catalogue: {name!r}"
            )


def dictionary_from(
    environment: Mapping[str, str],
) -> tuple[Dictionary | None, httpx.AsyncClient | None]:
    """A word leaves the instance only where its configuration says so (WORD-021)."""
    contact = environment.get(DICTIONARY_CONTACT_VARIABLE, "")
    if not CONTACT.fullmatch(contact):
        raise ConfigurationError(
            f"{DICTIONARY_CONTACT_VARIABLE} is longer than 200 characters, or holds a parenthesis "
            "or a character that is not printable ASCII"
        )
    name = environment.get(DICTIONARY_VARIABLE, "")
    match name:
        case "wiktionary":
            client = wiktionary.new_client(contact or None)
            return wiktionary.WiktionaryDictionary(client), client
        case "fixed":
            return FixedDictionary(), None
        case "none" | "":
            return None, None
        case _:
            raise ConfigurationError(f"{DICTIONARY_VARIABLE} names no known dictionary: {name!r}")


def retention_from(environment: Mapping[str, str]) -> RetentionPeriod | None:
    """Photos and raw answers are kept only where the configuration says for how long."""
    value = environment.get(KEEP_PHOTOS_VARIABLE, "")
    if not value:
        return None
    if value == "on":
        return RetentionPeriod(DEFAULT_RETENTION_DAYS)
    if DAYS.fullmatch(value) and int(value) <= MOST_RETENTION_DAYS:
        return RetentionPeriod(int(value))
    raise ConfigurationError(
        f"{KEEP_PHOTOS_VARIABLE} is neither on nor a number of days "
        f"from 1 to {MOST_RETENTION_DAYS}: {value!r}"
    )


def production() -> Production:
    """Configure the adapters from the environment. Nothing connects before its first use."""
    catalogue, catalogue_client = catalogue_from(os.environ)
    retention = retention_from(os.environ)
    dictionary, dictionary_client = dictionary_from(os.environ)
    engine = create_engine(os.environ[DATABASE_URL_VARIABLE])
    worker = httpx.AsyncClient(
        base_url=os.environ[WORKER_URL_VARIABLE], timeout=ATTEMPT_TIME_LIMIT.total_seconds()
    )
    wiring = Wiring(
        database=PostgresDatabase(engine),
        assessor=HttpAssessor(worker, time_limit=ATTEMPT_TIME_LIMIT),
        recogniser=HttpRecogniser(
            worker, photo_time_limit=PHOTO_TIME_LIMIT, text_time_limit=TEXT_TIME_LIMIT
        ),
        page_reader=HttpPageReader(worker, time_limit=PAGE_TIME_LIMIT),
        page_break_checker=HttpPageBreakChecker(worker, time_limit=PAGE_BREAK_TIME_LIMIT),
        story_note_writer=HttpStoryNoteWriter(worker, time_limit=STORY_NOTE_TIME_LIMIT),
        reteller=HttpReteller(worker, time_limit=RETELLING_TIME_LIMIT),
        hard_word_finder=HttpHardWordFinder(worker, time_limit=HARD_WORD_TIME_LIMIT),
        underline_finder=HttpUnderlineFinder(worker, time_limit=UNDERLINE_TIME_LIMIT),
        catalogue=catalogue,
        hasher=Argon2Hasher(),
        tokens=SecretTokens(),
        identifiers=TimeOrderedIdentifiers(),
        clock=SystemClock(),
        dictionary=dictionary,
        keeping=None
        if retention is None
        else Keeping(
            retention,
            HttpRawAnswerModels(
                worker,
                page_time_limit=PAGE_TIME_LIMIT,
                underline_time_limit=UNDERLINE_TIME_LIMIT,
                assessment_time_limit=ATTEMPT_TIME_LIMIT,
            ),
        ),
    )
    return Production(
        wiring=wiring,
        engine=engine,
        worker=worker,
        catalogue_client=catalogue_client,
        dictionary_client=dictionary_client,
    )


def create_app() -> FastAPI:
    """The application that the server process runs."""
    instance = production()
    background = BackgroundWork()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        task = asyncio.create_task(
            run_background_work(
                instance.wiring.assessment, instance.wiring.story_notes, instance.wiring.kept
            )
        )
        background.task = task
        try:
            yield
        finally:
            _ = task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await instance.close()

    secure_cookie = INSECURE_COOKIE_VARIABLE not in os.environ
    return build_app(
        instance.wiring, secure_cookie=secure_cookie, lifespan=lifespan, background=background
    )
