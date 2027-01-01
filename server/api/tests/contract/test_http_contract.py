"""The running core server keeps the HTTP contract.

Schemathesis derives requests from ``api/openapi.yaml`` and checks every
answer against it. The core server runs on PostgreSQL; the assessment worker
is a fake.

A request is refused in more ways than it succeeds, and a refusal has one
shape. The test therefore signs a reader in for every operation and prepares
the book or the reading session that a request names, and it fails when an
operation never gave an answer that the contract documents as a success.
"""
# Schemathesis publishes incomplete types. These rules are off in this file only.
# pyright: reportUnknownMemberType=false, reportUnknownParameterType=false
# pyright: reportUntypedFunctionDecorator=false, reportMissingTypeArgument=false
# pyright: reportUnknownVariableType=false

import asyncio
from collections.abc import Generator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Literal
from uuid import UUID

import pytest
import schemathesis
from fastapi import FastAPI
from schemathesis.checks import positive_data_acceptance
from schemathesis.core.result import Ok

from dogear_adapters.fakes import (
    PlainHasher,
    ScriptedAssessor,
    ScriptedCatalogue,
    ScriptedHardWordFinder,
    ScriptedPageBreakChecker,
    ScriptedPageReader,
    ScriptedRecogniser,
    ScriptedReteller,
    ScriptedStoryNoteWriter,
    ScriptedUnderlineFinder,
)
from dogear_adapters.postgres.storage import PostgresDatabase, create_engine
from dogear_adapters.system import SecretTokens, SystemClock, TimeOrderedIdentifiers
from dogear_api.composition import Wiring, build_app
from dogear_application.accounts import SignedIn
from dogear_application.books import BookDetails
from dogear_application.ports import Candidate, ReadPages
from dogear_application.reading import ReadingSessionView
from dogear_domain.accounts import THEMES, Account
from dogear_domain.assessment import Question
from dogear_domain.books import Author, Book, BookTitle, Recognition, new_cover
from dogear_domain.challenges import ChallengeAnswer, ChallengeOffer
from dogear_domain.identifiers import (
    BookId,
    ChallengeId,
    QuestionId,
    ReadingSessionId,
    ScanId,
)
from dogear_domain.language import Language
from dogear_domain.reading import ReadPage
from dogear_domain.rejection import Rejected
from dogear_domain.skills import SKILLS

CONTRACT = Path(__file__).parents[4] / "api" / "openapi.yaml"
SIGN_IN_COOKIE = "dogear_sign_in"
# The examples of the contract. Its credentials sign in, and its moments
# continue a reading session that the test prepared.
CREDENTIALS = ("bookworm", "correct horse battery staple")
PARENT_CREDENTIALS = ("parent", "correct horse battery staple")
# The operations that only a parent may use. Every other operation is a reader's.
PARENT_OPERATIONS = frozenset(
    {
        "GET /accounts",
        "PUT /accounts/{accountId}/app-language",
        "PUT /accounts/{accountId}/book-languages",
        "PUT /accounts/{accountId}/tier",
        "GET /accounts/{accountId}/reading",
        "GET /accounts/{accountId}/statistics",
        "GET /accounts/{accountId}/reading-sessions",
        "GET /accounts/{accountId}/reading-sessions/{readingSessionId}",
        "GET /accounts/{accountId}/books",
    }
)
STARTED = datetime(2026, 3, 14, 16, 0, tzinfo=UTC)
STOPPED = datetime(2026, 3, 14, 16, 20, tzinfo=UTC)
WRITTEN = datetime(2026, 3, 14, 16, 25, tzinfo=UTC)
SUMMARY = "A fox outwits a crow."
# The cover that the scripted catalogue gives, and the candidate that it finds.
COVER_ID = "8461797"
PICTURE = b"\xff\xd8\xff\xe0 a picture of a fox"
FOX = Candidate(
    title="The Fox and the Crow",
    author="Aesop",
    language=Language("en"),
    page_count=48,
    other_page_counts=(52,),
    cover_id=COVER_ID,
)

type State = Literal["reading", "awaiting_summary", "assessed"]
# The identifier that Schemathesis generates decides what a request finds, so
# an example that Hypothesis repeats finds the same. An identifier has one of
# four kinds: its number modulo 4. The first kind names nothing, so the
# answer for an unknown book or reading session is checked. The identifiers
# in the examples of the contract are of the last two kinds.
KINDS = 4
NOTHING = 0
# The state of the reading session that a request finds, for each kind of
# identifier. In the last kind the operation succeeds.
PREPARED: dict[str, tuple[State | None, State, State, State]] = {
    "GET /reading-sessions/{readingSessionId}": (None, "reading", "awaiting_summary", "assessed"),
    "DELETE /reading-sessions/{readingSessionId}": (
        None,
        "assessed",
        "reading",
        "awaiting_summary",
    ),
    "DELETE /reading-sessions/{readingSessionId}/scans/{scanId}": (
        None,
        "reading",
        "awaiting_summary",
        "awaiting_summary",
    ),
    "PUT /reading-sessions/{readingSessionId}/stop": (
        None,
        "awaiting_summary",
        "reading",
        "reading",
    ),
    "PUT /reading-sessions/{readingSessionId}/timer": (
        None,
        "assessed",
        "reading",
        "awaiting_summary",
    ),
    "PUT /reading-sessions/{readingSessionId}/summary": (
        None,
        "reading",
        "awaiting_summary",
        "awaiting_summary",
    ),
    "PUT /reading-sessions/{readingSessionId}/completion": (
        None,
        "reading",
        "awaiting_summary",
        "awaiting_summary",
    ),
    "PUT /reading-sessions/{readingSessionId}/scans/{scanId}": (
        None,
        "reading",
        "awaiting_summary",
        "awaiting_summary",
    ),
    "PUT /reading-sessions/{readingSessionId}/retellings/{language}": (
        None,
        "reading",
        "assessed",
        "assessed",
    ),
    "PUT /reading-sessions/{readingSessionId}/assessment-request": (
        None,
        "reading",
        "assessed",
        "assessed",
    ),
    "PUT /reading-sessions/{readingSessionId}/answers/{questionId}": (
        None,
        "reading",
        "assessed",
        "assessed",
    ),
    "PUT /reading-sessions/{readingSessionId}/reading-time": (
        None,
        "reading",
        "assessed",
        "assessed",
    ),
}
PREPARED["GET /accounts/{accountId}/reading-sessions/{readingSessionId}"] = (
    None,
    "awaiting_summary",
    "assessed",
    "assessed",
)
PREPARED["GET /reading-sessions/{readingSessionId}/word-suggestions"] = (
    None,
    "reading",
    "assessed",
    "awaiting_summary",
)
PAGES_COMPLETE = "PUT /reading-sessions/{readingSessionId}/assessment-request"
READING_TIME = "PUT /reading-sessions/{readingSessionId}/reading-time"
# The body with which an operation succeeds, where a generated one mostly does not.
BODIES: dict[str, dict[str, str | int]] = {
    PAGES_COMPLETE: {"language": "nl"},
    READING_TIME: {"minutes": 1},
}
ANSWER = "PUT /reading-sessions/{readingSessionId}/answers/{questionId}"
RETELLING = "PUT /reading-sessions/{readingSessionId}/retellings/{language}"
FINISHED_BOOK = "PUT /books/{bookId}/finished"
BOOK_PROGRESS = "GET /books/{bookId}/progress"
DELETED_BOOK = "DELETE /books/{bookId}"
# The most that the contract allows as a price.
MOST_PRICE = 100_000_000
# The cover of the household's book, and the cover of the catalogue, are found by
# an identifier of the last kind and an odd one.
COVER_OF_A_BOOK = "GET /books/{bookId}/cover"
COVER_OF_A_CANDIDATE = "GET /catalogue-covers/{coverId}"
SUCCESS = range(200, 300)

schema = schemathesis.pytest.from_fixture("contract")


def label_of(case: schemathesis.Case) -> str:
    label = case.operation.label
    assert isinstance(label, str)
    return label


def kind_of(identifier: object) -> int:
    """Return the kind of a generated identifier. A malformed one names nothing."""
    try:
        return UUID(identifier).int % KINDS if isinstance(identifier, str) else NOTHING
    except ValueError:
        return NOTHING


def is_odd(identifier: str) -> bool:
    """Whether a generated identifier is a number and odd. A malformed one is not."""
    return identifier.isascii() and identifier.isdecimal() and int(identifier) % 2 == 1


BUY_THEME = "POST /account/themes"
# The first theme, at its price, and the reading that earns it: days in a row of
# 30 minutes, 60 points on the first and 65 on each later one.
PRICE_OF_THE_FIRST = 700
PURCHASE: dict[str, str | int] = {"theme": "meadow", "price": PRICE_OF_THE_FIRST}
DAYS_THAT_EARN_A_THEME = 11
READ_FOR_A_THEME = timedelta(minutes=30)


def is_a_purchase(body: object) -> bool:
    """Whether a generated body is a purchase that the contract allows."""
    match body:
        case {"theme": str(theme), "price": int(price), **others}:
            return (
                not others
                and theme in THEMES
                and not isinstance(price, bool)
                and 1 <= price <= MOST_PRICE
            )
        case _:
            return False


ANSWER_CHALLENGE = "PUT /challenges/{challengeId}/answer"
ANSWER_CHALLENGE_QUESTION = "PUT /challenges/{challengeId}/answers/{questionId}"
# One offer a day, so each prepared offer gets a day of its own.
DAYS_OF_OFFERS = count()


@dataclass(frozen=True, slots=True)
class Household:
    """A reader who can sign in, and a book."""

    wiring: Wiring
    reader: Account
    book: Book

    async def challenge(self, *, accepted: bool) -> tuple[str, str]:
        """Store the newest offer of the reader, a check of words, and give one question."""
        identifiers = self.wiring.identifiers
        now = self.wiring.clock.now()
        offer = ChallengeOffer(
            ChallengeId(identifiers.new()),
            self.reader.id,
            "earlier_words",
            now,
            date(2000, 1, 1) + timedelta(days=next(DAYS_OF_OFFERS)),
            target=4,
        )
        question = Question(
            QuestionId(identifiers.new()), "Who?", ("a", "b", "c"), 0, "The fox.", None, "word"
        )
        async with self.wiring.database.begin() as work:
            assert await work.challenges.add(offer, (question,))
            if accepted:
                answer = ChallengeAnswer("accepted", now, now.date())
                await work.challenges.add_answer(offer.id, answer)
        return str(offer.id), str(question.id)

    async def prepare_challenge_path(self, case: schemathesis.Case) -> None:
        """Point the path of an operation on a challenge at one that it succeeds with."""
        label = label_of(case)
        kind = kind_of(case.path_parameters.get("challengeId"))
        if label not in {ANSWER_CHALLENGE, ANSWER_CHALLENGE_QUESTION} or kind == NOTHING:
            return
        challenge, question = await self.challenge(accepted=label == ANSWER_CHALLENGE_QUESTION)
        case.path_parameters["challengeId"] = challenge
        if (
            label == ANSWER_CHALLENGE_QUESTION
            and kind_of(case.path_parameters.get("questionId")) != NOTHING
        ):
            case.path_parameters["questionId"] = question

    async def sign_in(self, credentials: tuple[str, str]) -> str:
        signed_in = await self.wiring.accounts.sign_in(*credentials)
        assert isinstance(signed_in, SignedIn)
        return signed_in.token

    async def reading_session(self, state: State) -> ReadingSessionId:
        """Record a new reading session of the reader, up to the given state."""
        reading = self.wiring.reading
        session = ReadingSessionId(self.wiring.identifiers.new())
        _ = await reading.start(self.reader.id, session, self.book.id, STARTED)
        if state != "reading":
            _ = await reading.stop(self.reader.id, session, STOPPED)
        if state == "assessed":
            scan = ScanId(self.wiring.identifiers.new())
            _ = await reading.scan(self.reader.id, session, scan, PICTURE, STOPPED)
            _ = await reading.submit_summary(self.reader.id, session, SUMMARY, WRITTEN)
            _ = await reading.pages_complete(self.reader.id, session, "en")
            while await self.wiring.assessment.assess_next():
                pass
        return session

    async def question_of(self, session: ReadingSessionId) -> str:
        view = await self.wiring.reading.get(self.reader.id, session)
        assert isinstance(view, ReadingSessionView)
        assert view.quiz is not None
        return str(view.quiz.questions[0].question.id)

    async def unread_book(self) -> BookId:
        """Add a book of the reader for a deletion, which the household's book outlives."""
        book = await self.wiring.books.add(self.reader.id, "The Crow", "en", None)
        assert isinstance(book, Book)
        return book.id

    async def prepare_book_path(self, case: schemathesis.Case) -> None:
        """Point the path of an operation on a book at one that it succeeds with."""
        if (
            label_of(case) == COVER_OF_A_BOOK
            and kind_of(case.path_parameters.get("bookId")) == KINDS - 1
        ):
            case.path_parameters["bookId"] = str(self.book.id)
        if (
            label_of(case) == FINISHED_BOOK
            and kind_of(case.path_parameters.get("bookId")) != NOTHING
        ):
            case.path_parameters["bookId"] = str(self.book.id)
        if (
            label_of(case) == BOOK_PROGRESS
            and kind_of(case.path_parameters.get("bookId")) != NOTHING
        ):
            case.path_parameters["bookId"] = str(self.book.id)
        if (
            label_of(case) == DELETED_BOOK
            and kind_of(case.path_parameters.get("bookId")) != NOTHING
        ):
            case.path_parameters["bookId"] = str(await self.unread_book())

    async def prepare(self, case: schemathesis.Case) -> None:
        """Point the request at the book or the reading session that its identifier chose."""
        if isinstance(case.body, dict) and kind_of(case.body.get("bookId")) != NOTHING:
            case.body["bookId"] = str(self.book.id)
        await self.prepare_book_path(case)
        await self.prepare_challenge_path(case)
        if label_of(case) == BUY_THEME and is_a_purchase(case.body):
            case.body = dict(PURCHASE)
        if (
            label_of(case)
            in {
                "PUT /accounts/{accountId}/app-language",
                "PUT /accounts/{accountId}/book-languages",
                "PUT /accounts/{accountId}/tier",
                "GET /accounts/{accountId}/reading",
                "GET /accounts/{accountId}/statistics",
                "GET /accounts/{accountId}/reading-sessions",
                "GET /accounts/{accountId}/reading-sessions/{readingSessionId}",
                "GET /accounts/{accountId}/books",
            }
            and kind_of(case.path_parameters.get("accountId")) != NOTHING
        ):
            case.path_parameters["accountId"] = str(self.reader.id)
        cover: object = case.path_parameters.get("coverId")
        if label_of(case) == COVER_OF_A_CANDIDATE and is_odd(str(cover)):
            case.path_parameters["coverId"] = COVER_ID
        if (
            label_of(case) == RETELLING
            and kind_of(case.path_parameters.get("readingSessionId")) == KINDS - 1
        ):
            case.path_parameters["language"] = "nl"
        body = BODIES.get(label_of(case))
        if body and kind_of(case.path_parameters.get("readingSessionId")) == KINDS - 1:
            case.body = dict(body)
        states = PREPARED.get(label_of(case))
        state = states[kind_of(case.path_parameters.get("readingSessionId"))] if states else None
        if state is None:
            return
        session = await self.reading_session(state)
        case.path_parameters["readingSessionId"] = str(session)
        if (
            label_of(case) == ANSWER
            and state == "assessed"
            and kind_of(case.path_parameters.get("questionId")) != NOTHING
        ):
            case.path_parameters["questionId"] = await self.question_of(session)


@dataclass(frozen=True, slots=True)
class Answers:
    """How many requests each operation got, and the statuses it answered."""

    asked: dict[str, int] = field(default_factory=dict)
    statuses: dict[str, list[int]] = field(default_factory=dict)

    def ask(self, operation: str) -> None:
        self.asked[operation] = self.asked.get(operation, 0) + 1

    def record(self, operation: str, status: int) -> None:
        self.statuses.setdefault(operation, []).append(status)

    def lacks_success(self, operation: str) -> bool:
        """Whether every request was answered, and none with a success.

        A request without an answer failed a check, and that failure reports the
        operation. A recorded status passed the checks. A success among them is one
        that the contract documents for the operation. The others are refusals: a
        documented one, or the refusal of a method that the contract does not give
        the path, such as 405.
        """
        statuses = self.statuses.get(operation, [])
        succeeded = any(status in SUCCESS for status in statuses)
        return len(statuses) == self.asked.get(operation, 0) and not succeeded


OWLS = Recognition(
    title=BookTitle("A Tale of Three Owls"),
    author=Author("Ada Quill"),
    isbn=None,
    language=Language("en"),
)


@pytest.fixture(scope="session")
def wiring(database_url: str) -> Wiring:
    cover = new_cover(PICTURE)
    assert not isinstance(cover, Rejected)
    # Without a pool, no connection outlives the event loop of one request.
    return Wiring(
        database=PostgresDatabase(create_engine(database_url, pooled=False)),
        assessor=ScriptedAssessor(),
        recogniser=ScriptedRecogniser(answer=OWLS),
        page_reader=ScriptedPageReader(
            answer=ReadPages(
                pages=[
                    ReadPage(number=1, text="The fox waits.", framing="whole", legibility="clear")
                ],
                model="fixed",
            )
        ),
        page_break_checker=ScriptedPageBreakChecker(),
        story_note_writer=ScriptedStoryNoteWriter(),
        reteller=ScriptedReteller(),
        hard_word_finder=ScriptedHardWordFinder(answer=["waits"]),
        underline_finder=ScriptedUnderlineFinder(),
        catalogue=ScriptedCatalogue(candidates=[FOX], covers={COVER_ID: cover}),
        hasher=PlainHasher(),
        tokens=SecretTokens(),
        identifiers=TimeOrderedIdentifiers(),
        clock=SystemClock(),
    )


@pytest.fixture(scope="session")
def app(wiring: Wiring) -> FastAPI:
    return build_app(wiring)


async def read_on_days(wiring: Wiring, reader: Account, days: int) -> None:
    """Handed-in reading sessions on days in a row, in a book of their own."""
    book = await wiring.books.add(reader.id, "The Owl", "en", None)
    assert isinstance(book, Book)
    for number in range(days):
        session = ReadingSessionId(wiring.identifiers.new())
        start = STARTED - timedelta(days=days - number)
        stop = start + READ_FOR_A_THEME
        _ = await wiring.reading.start(reader.id, session, book.id, start)
        _ = await wiring.reading.stop(reader.id, session, stop)
        _ = await wiring.reading.complete_without_summary(reader.id, session, stop)
        assert await wiring.reading.pages_complete(reader.id, session, "en") is None


async def prepare_household(wiring: Wiring, operation: str, name: str) -> Household:
    """A reader with something of each kind that an answer can tell, so that none is empty.

    The reader has goals, book languages, a streak, a finished book, a book with
    a bookmark and reading sessions that are not handed in.
    """
    created = await wiring.accounts.create(name, "reader", CREDENTIALS[1])
    assert isinstance(created, Account)
    reader = await wiring.accounts.set_goals(created, SKILLS)
    assert isinstance(reader, Account)
    assert isinstance(
        await wiring.accounts.set_book_languages(reader, reader.id, ["en", "nl"]), Account
    )
    details = BookDetails("Aesop", COVER_ID)
    book = await wiring.books.add(reader.id, "The Fox and the Crow", "en", 48, details)
    assert isinstance(book, Book)
    assert book.has_cover
    household = Household(wiring, reader, book)
    _ = await household.reading_session("assessed")
    assert await wiring.reading.finish_book(reader.id, book.id, WRITTEN) is None
    bookmarked = await wiring.books.add(reader.id, "The Crow and the Pitcher", "en", 52, details)
    assert isinstance(bookmarked, Book)
    _ = await replace(household, book=bookmarked).reading_session("assessed")
    _ = await household.reading_session("reading")
    _ = await household.reading_session("awaiting_summary")
    await read_on_days(wiring, reader, DAYS_THAT_EARN_A_THEME if operation == BUY_THEME else 1)
    if operation == BUY_THEME:
        assert await wiring.rewards.balance(reader) >= PRICE_OF_THE_FIRST
    return household


def operations_of(loaded: schemathesis.BaseSchema) -> list[str]:
    return [result.ok().label for result in loaded.get_all_operations() if isinstance(result, Ok)]


@pytest.fixture(scope="session")
def households(wiring: Wiring) -> dict[str, Household]:
    """A reader for each operation.

    The work of a request grows with what its reader has read, so the reading
    sessions that one operation prepares slow down no other.
    """

    async def prepare() -> dict[str, Household]:
        name, password = PARENT_CREDENTIALS
        assert isinstance(await wiring.accounts.create(name, "parent", password), Account)
        # The reader of the examples, who signs in with them.
        assert isinstance(
            await wiring.accounts.create(CREDENTIALS[0], "reader", CREDENTIALS[1]), Account
        )
        return {
            operation: await prepare_household(wiring, operation, f"{CREDENTIALS[0]} {number}")
            for number, operation in enumerate(
                operations_of(schemathesis.openapi.from_path(CONTRACT)), start=1
            )
        }

    return asyncio.run(prepare())


def operation_of(_case: schemathesis.Case, context: schemathesis.AuthContext) -> str:
    return context.operation.label


@pytest.fixture(scope="session")
def contract(app: FastAPI, households: dict[str, Household]) -> schemathesis.BaseSchema:
    loaded = schemathesis.openapi.from_path(CONTRACT)
    loaded.app = app
    # Every operation signs in here, before Hypothesis draws: a draw must not use
    # the random state, and signing in does.
    tokens = {
        operation: asyncio.run(
            household.sign_in(
                PARENT_CREDENTIALS
                if operation in PARENT_OPERATIONS
                else (household.reader.name, CREDENTIALS[1])
            )
        )
        for operation, household in households.items()
    }

    # Schemathesis asks for the sign-in of a request and leaves it out of a
    # request that checks the answer to a missing sign-in. Each operation has
    # a sign-in of its own, so the requests that sign out end no other. An
    # answer 401 is checked as it is, without a second attempt.
    @loaded.auth(cache_by_key=operation_of, retry_on=[])
    class SignIn:
        def get(self, _case: schemathesis.Case, context: schemathesis.AuthContext) -> str:
            return tokens[context.operation.label]

        def set(
            self, case: schemathesis.Case, data: str, _context: schemathesis.AuthContext
        ) -> None:
            case.cookies[SIGN_IN_COOKIE] = data

    return loaded


@pytest.fixture
def answers(contract: schemathesis.BaseSchema) -> Generator[Answers]:
    """Guard the test itself: an operation that only refuses has one shape of answer checked."""
    answers = Answers()
    yield answers
    unchecked = [
        operation for operation in operations_of(contract) if answers.lacks_success(operation)
    ]
    assert not unchecked, (
        "No request got an answer that the contract documents as a success, so only"
        f" refusals were checked of: {', '.join(unchecked)}. Sign the request in and"
        " prepare what the operation needs in Household.prepare, or give the contract"
        " an example that succeeds."
    )


@schema.parametrize()
def test_the_core_server_keeps_the_http_contract(
    case: schemathesis.Case, households: dict[str, Household], answers: Answers
) -> None:
    asyncio.run(households[label_of(case)].prepare(case))
    answers.ask(label_of(case))
    # The bounds of a title or a summary live in the domain, so the core server
    # refuses some requests that are valid by the contract. It answers them with
    # 422 and a code; Schemathesis expects valid data to be accepted.
    response = case.call_and_validate(excluded_checks=[positive_data_acceptance])
    answers.record(label_of(case), response.status_code)
