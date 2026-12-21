"""The catalogue of an instance that sends no search anywhere."""

from collections.abc import Sequence
from typing import override

from dogear_application.ports import Candidate, Catalogue, CatalogueRejection, CoverRejection
from dogear_domain.books import Cover, SearchText
from dogear_domain.rejection import Rejected


class NoCatalogue(Catalogue):
    """Sends nothing and always answers that the catalogue is unavailable."""

    @override
    async def search(self, text: SearchText) -> Sequence[Candidate] | Rejected[CatalogueRejection]:
        return Rejected("book_catalogue_unavailable")

    @override
    async def cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        return Rejected("book_catalogue_unavailable")
