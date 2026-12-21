"""The covers that the catalogue gave last, kept in the memory of the process.

A person sees the cover of a candidate and adds the book a little later. The
catalogue can take seconds for a cover, so the second answer comes from here.
"""

from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import override

from dogear_application.ports import Candidate, Catalogue, CatalogueRejection, CoverRejection
from dogear_domain.books import Cover, SearchText
from dogear_domain.rejection import Rejected

# A cover is at most 1 MiB, so the covers take at most 32 MiB.
MOST_COVERS = 32


@dataclass(frozen=True, slots=True)
class RecentCovers(Catalogue):
    """Asks the catalogue for each search, and for a cover that is not a recent one."""

    catalogue: Catalogue
    # The cover that was used longest ago comes first.
    covers: OrderedDict[str, Cover] = field(default_factory=OrderedDict)

    @override
    async def search(self, text: SearchText) -> Sequence[Candidate] | Rejected[CatalogueRejection]:
        return await self.catalogue.search(text)

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        kept = self.covers.get(cover_id)
        answer = await self.catalogue.cover(cover_id) if kept is None else kept
        if isinstance(answer, Rejected):
            return answer
        self.covers[cover_id] = answer
        self.covers.move_to_end(cover_id)
        if len(self.covers) > MOST_COVERS:
            _ = self.covers.popitem(last=False)
        return answer
