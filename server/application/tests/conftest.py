"""The use cases, wired to in-memory fakes at every port."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    PlainHasher,
    ScriptedAssessor,
    ScriptedCatalogue,
    ScriptedHardWordFinder,
    ScriptedPageBreakChecker,
    ScriptedPageReader,
    ScriptedRecogniser,
    ScriptedUnderlineFinder,
    SequentialIdentifiers,
    SequentialTokens,
)
from dogear_application.accounts import AccountUseCases
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.ports import PasswordHash
from dogear_application.reading import ReadingUseCases
from dogear_application.words import WordUseCases
from dogear_domain.accounts import Account, AccountName
from dogear_domain.identifiers import AccountId

NOW = datetime(2026, 3, 14, 17, 0, tzinfo=UTC)


@pytest.fixture
def database() -> MemoryDatabase:
    return MemoryDatabase()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def identifiers() -> SequentialIdentifiers:
    return SequentialIdentifiers()


@pytest.fixture
def catalogue() -> ScriptedCatalogue:
    return ScriptedCatalogue()


@pytest.fixture
def recogniser() -> ScriptedRecogniser:
    return ScriptedRecogniser()


@pytest.fixture
def assessor() -> ScriptedAssessor:
    return ScriptedAssessor()


@pytest.fixture
def accounts(
    database: MemoryDatabase, clock: FixedClock, identifiers: SequentialIdentifiers
) -> AccountUseCases:
    return AccountUseCases(
        database=database,
        hasher=PlainHasher(),
        tokens=SequentialTokens(),
        identifiers=identifiers,
        clock=clock,
    )


@pytest.fixture
def books(
    database: MemoryDatabase,
    clock: FixedClock,
    identifiers: SequentialIdentifiers,
    catalogue: ScriptedCatalogue,
    recogniser: ScriptedRecogniser,
) -> BookUseCases:
    return BookUseCases(
        database=database,
        identifiers=identifiers,
        clock=clock,
        catalogue=catalogue,
        recogniser=recogniser,
    )


@pytest.fixture
def page_reader() -> ScriptedPageReader:
    return ScriptedPageReader()


@pytest.fixture
def page_break_checker() -> ScriptedPageBreakChecker:
    return ScriptedPageBreakChecker()


@pytest.fixture
async def with_readers(database: MemoryDatabase) -> MemoryDatabase:
    """The database with the accounts of the readers that the reading sessions name."""
    async with database.begin() as work:
        for number in (101, 102):
            account = Account(
                id=AccountId(UUID(int=number)), name=AccountName(f"Reader {number}"), role="reader"
            )
            _ = await work.accounts.add(account, PasswordHash("a hash"))
    return database


@pytest.fixture
def words(database: MemoryDatabase, clock: FixedClock) -> WordUseCases:
    return WordUseCases(database=database, finder=ScriptedHardWordFinder(), clock=clock)


@pytest.fixture
def reading(
    with_readers: MemoryDatabase,
    clock: FixedClock,
    identifiers: SequentialIdentifiers,
    page_reader: ScriptedPageReader,
    page_break_checker: ScriptedPageBreakChecker,
) -> ReadingUseCases:
    return ReadingUseCases(
        database=with_readers,
        identifiers=identifiers,
        clock=clock,
        page_reader=page_reader,
        page_break_checker=page_break_checker,
        underline_finder=ScriptedUnderlineFinder(),
    )


@pytest.fixture
def assessment(
    database: MemoryDatabase,
    clock: FixedClock,
    identifiers: SequentialIdentifiers,
    assessor: ScriptedAssessor,
) -> AssessmentUseCases:
    return AssessmentUseCases(
        database=database, assessor=assessor, identifiers=identifiers, clock=clock
    )
