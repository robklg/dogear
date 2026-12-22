"""A catalogue that asks a second one where the first finds nothing.

A page that the primary catalogue leaves empty is answered by the fallback.
The primary holds no later page of a search that it leaves empty on page 1,
and every later page of a search that it answers on page 1 is not empty, so
the pages of one search come from one catalogue and need no memory of the
choice. An outage of the primary is an outage: the fallback answers only
where the primary answered that it knows no book. The pair shares one time
limit for a question: the fallback gets what the primary leaves of it.
"""

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from typing import override

from dogear_adapters.open_library import TIME_LIMIT, answer_of, unavailable
from dogear_application.ports import CandidatePage, Catalogue, CatalogueRejection, CoverRejection
from dogear_domain.books import Cover, Search
from dogear_domain.rejection import Rejected


@dataclass(frozen=True, slots=True)
class FallbackCatalogue(Catalogue):
    primary: Catalogue
    fallback: Catalogue
    time_limit: timedelta = TIME_LIMIT

    @override
    async def search(self, search: Search) -> CandidatePage | Rejected[CatalogueRejection]:
        deadline = asyncio.get_running_loop().time() + self.time_limit.total_seconds()
        page = await self.primary.search(search)
        if isinstance(page, Rejected) or page.candidates:
            return page
        if asyncio.get_running_loop().time() >= deadline:
            return unavailable("timeout")
        return await answer_of(self.fallback.search(search), deadline)

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        """Each catalogue knows its own identifiers and calls another one's unknown."""
        deadline = asyncio.get_running_loop().time() + self.time_limit.total_seconds()
        cover = await self.primary.cover(cover_id)
        if cover == Rejected("book_cover_unknown"):
            if asyncio.get_running_loop().time() >= deadline:
                return unavailable("timeout")
            return await answer_of(self.fallback.cover(cover_id), deadline)
        return cover
