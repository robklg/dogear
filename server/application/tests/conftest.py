"""The use cases, wired to in-memory fakes at every port."""

from datetime import UTC, datetime

import pytest

from dogear_adapters.fakes import (
    FixedClock,
    MemoryDatabase,
    PlainHasher,
    ScriptedAssessor,
    ScriptedCatalogue,
    ScriptedPageBreakChecker,
    ScriptedPageReader,
    ScriptedRecogniser,
    SequentialIdentifiers,
    SequentialTokens,
)
from dogear_application.accounts import AccountUseCases
from dogear_application.assessment import AssessmentUseCases
from dogear_application.books import BookUseCases
from dogear_application.reading import ReadingUseCases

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
def reading(
    database: MemoryDatabase,
    clock: FixedClock,
    identifiers: SequentialIdentifiers,
    page_reader: ScriptedPageReader,
    page_break_checker: ScriptedPageBreakChecker,
) -> ReadingUseCases:
    return ReadingUseCases(
        database=database,
        identifiers=identifiers,
        clock=clock,
        page_reader=page_reader,
        page_break_checker=page_break_checker,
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
