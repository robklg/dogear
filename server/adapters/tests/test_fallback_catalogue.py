import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
from typing import override

import pytest

from dogear_adapters.fallback_catalogue import FallbackCatalogue
from dogear_application.ports import (
    Candidate,
    CandidatePage,
    Catalogue,
    CatalogueRejection,
    CoverRejection,
)
from dogear_domain.books import Cover, Search, SearchText
from dogear_domain.rejection import Rejected

PRIMARY_BOOK = Candidate(title="From the primary")
FALLBACK_BOOK = Candidate(title="From the fallback")
JPEG = Cover(b"\xff\xd8\xff-a cover")
OUTAGE: Rejected[CatalogueRejection] = Rejected("book_catalogue_unavailable")


@dataclass(slots=True)
class Scripted(Catalogue):
    """Answers each page from a table, and keeps the searches it was asked."""

    pages: dict[int, CandidatePage | Rejected[CatalogueRejection]] = field(default_factory=dict)
    covers: dict[str, Cover | Rejected[CoverRejection]] = field(default_factory=dict)
    searches: list[Search] = field(default_factory=list)
    cover_asks: list[str] = field(default_factory=list)
    delay: float = 0.0

    @override
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        self.searches.append(search)
        await asyncio.sleep(self.delay)
        return self.pages.get(search.page, CandidatePage([], more=False))

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        self.cover_asks.append(cover_id)
        await asyncio.sleep(self.delay)
        return self.covers.get(cover_id, Rejected("book_cover_unknown"))


def search_of(page: int = 1) -> Search:
    return Search(SearchText("owls"), None, None, page)


@pytest.mark.requirement("BOOK-013")
async def test_a_page_that_the_primary_finds_is_answered_without_the_fallback() -> None:
    primary = Scripted({1: CandidatePage([PRIMARY_BOOK], more=True)})
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=False)})

    answer = await FallbackCatalogue(primary, fallback).search(search_of())

    assert answer == CandidatePage([PRIMARY_BOOK], more=True)
    assert fallback.searches == []


@pytest.mark.requirement("BOOK-013")
async def test_a_first_page_that_the_primary_leaves_empty_is_answered_by_the_fallback() -> None:
    primary = Scripted()
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=True)})

    answer = await FallbackCatalogue(primary, fallback).search(search_of())

    assert answer == CandidatePage([FALLBACK_BOOK], more=True)
    assert fallback.searches == [search_of()]


@pytest.mark.requirement("BOOK-013")
async def test_the_later_pages_of_that_search_come_from_the_fallback_too() -> None:
    primary = Scripted()
    fallback = Scripted(
        {
            1: CandidatePage([FALLBACK_BOOK], more=True),
            2: CandidatePage([FALLBACK_BOOK], more=False),
        }
    )
    catalogue = FallbackCatalogue(primary, fallback)

    first = await catalogue.search(search_of(1))
    second = await catalogue.search(search_of(2))

    assert first == CandidatePage([FALLBACK_BOOK], more=True)
    assert second == CandidatePage([FALLBACK_BOOK], more=False)


@pytest.mark.requirement("BOOK-013")
async def test_a_later_page_that_the_primary_finds_is_never_mixed_with_the_fallback() -> None:
    primary = Scripted(
        {1: CandidatePage([PRIMARY_BOOK], more=True), 2: CandidatePage([PRIMARY_BOOK], more=False)}
    )
    fallback = Scripted({2: CandidatePage([FALLBACK_BOOK], more=False)})
    catalogue = FallbackCatalogue(primary, fallback)

    _ = await catalogue.search(search_of(1))
    second = await catalogue.search(search_of(2))

    assert second == CandidatePage([PRIMARY_BOOK], more=False)
    assert fallback.searches == []


@pytest.mark.requirement("BOOK-013")
async def test_nothing_found_by_either_is_an_empty_page() -> None:
    answer = await FallbackCatalogue(Scripted(), Scripted()).search(search_of())

    assert answer == CandidatePage([], more=False)


@pytest.mark.requirement("BOOK-013")
@pytest.mark.requirement("BOOK-004")
async def test_an_outage_of_the_primary_is_an_outage_and_asks_no_fallback() -> None:
    primary = Scripted({1: OUTAGE, 2: OUTAGE})
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=False)})
    catalogue = FallbackCatalogue(primary, fallback)

    assert await catalogue.search(search_of(1)) == OUTAGE
    assert await catalogue.search(search_of(2)) == OUTAGE
    assert fallback.searches == []


@pytest.mark.requirement("BOOK-004")
async def test_an_outage_of_the_fallback_is_an_outage() -> None:
    fallback = Scripted({1: OUTAGE})

    assert await FallbackCatalogue(Scripted(), fallback).search(search_of()) == OUTAGE


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_that_the_primary_knows_is_not_asked_of_the_fallback() -> None:
    primary = Scripted(covers={"22": JPEG})
    fallback = Scripted()

    assert await FallbackCatalogue(primary, fallback).cover("22") == JPEG
    assert fallback.cover_asks == []


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_that_the_primary_does_not_know_is_asked_of_the_fallback() -> None:
    primary = Scripted()
    fallback = Scripted(covers={"gb-abc": JPEG})
    catalogue = FallbackCatalogue(primary, fallback)

    assert await catalogue.cover("gb-abc") == JPEG
    assert await catalogue.cover("gb-other") == Rejected("book_cover_unknown")


@pytest.mark.requirement("BOOK-005")
async def test_an_outage_of_the_primary_for_a_cover_is_an_outage() -> None:
    primary = Scripted(covers={"22": OUTAGE})
    fallback = Scripted(covers={"22": JPEG})

    assert await FallbackCatalogue(primary, fallback).cover("22") == OUTAGE
    assert fallback.cover_asks == []


BUDGET = timedelta(seconds=1)


@pytest.mark.requirement("BOOK-004")
async def test_the_fallback_gets_only_what_is_left_of_the_budget_of_the_pair() -> None:
    primary = Scripted(delay=0.8)
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=False)}, delay=0.6)
    catalogue = FallbackCatalogue(primary, fallback, time_limit=BUDGET)

    started = asyncio.get_running_loop().time()
    answer = await catalogue.search(search_of())

    assert answer == OUTAGE
    assert fallback.searches == [search_of()]
    assert asyncio.get_running_loop().time() - started < 1.15


@pytest.mark.requirement("BOOK-004")
async def test_a_fallback_that_answers_within_what_is_left_is_heard() -> None:
    primary = Scripted(delay=0.3)
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=False)}, delay=0.2)

    answer = await FallbackCatalogue(primary, fallback, time_limit=BUDGET).search(search_of())

    assert answer == CandidatePage([FALLBACK_BOOK], more=False)


@pytest.mark.requirement("BOOK-004")
async def test_a_primary_that_uses_the_whole_budget_is_an_outage_without_the_fallback() -> None:
    primary = Scripted(delay=1.1)
    fallback = Scripted({1: CandidatePage([FALLBACK_BOOK], more=False)})
    catalogue = FallbackCatalogue(primary, fallback, time_limit=BUDGET)

    assert await catalogue.search(search_of()) == OUTAGE
    assert fallback.searches == []


@pytest.mark.requirement("BOOK-004")
async def test_a_cover_of_the_fallback_has_the_same_shared_budget() -> None:
    primary = Scripted(delay=0.8)
    fallback = Scripted(covers={"gb-abc": JPEG}, delay=0.6)

    answer = await FallbackCatalogue(primary, fallback, time_limit=BUDGET).cover("gb-abc")

    assert answer == Rejected("book_catalogue_unavailable")
