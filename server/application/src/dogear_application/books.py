"""Finding, adding and listing the books of the household."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from dogear_application.ports import (
    Candidate,
    Catalogue,
    CatalogueRejection,
    Clock,
    CoverRejection,
    Database,
    Identifiers,
)
from dogear_domain.books import (
    Book,
    BookRejection,
    Cover,
    SearchRejection,
    new_book,
    new_search_text,
)
from dogear_domain.identifiers import BookId
from dogear_domain.rejection import Rejected

MOST_CANDIDATES = 5


@dataclass(frozen=True, slots=True)
class BookUseCases:
    database: Database
    identifiers: Identifiers
    clock: Clock
    catalogue: Catalogue

    async def search(
        self, text: str
    ) -> Sequence[Candidate] | Rejected[SearchRejection | CatalogueRejection]:
        searched = new_search_text(text)
        if isinstance(searched, Rejected):
            return searched
        found = await self.catalogue.search(searched)
        if isinstance(found, Rejected):
            return found
        return found[:MOST_CANDIDATES]

    async def catalogue_cover(self, cover_id: str) -> Cover | Rejected[CoverRejection]:
        return await self.catalogue.cover(cover_id)

    async def stored_cover(self, book_id: BookId) -> Cover | Rejected[CoverRejection]:
        async with self.database.begin() as work:
            cover = await work.books.cover(book_id)
        if cover is None:
            return Rejected("book_cover_unknown")
        return cover

    async def add(
        self,
        title: str,
        language: str,
        page_count: int | None,
        author: str | None = None,
        cover_id: str | None = None,
    ) -> Book | Rejected[BookRejection]:
        book = new_book(BookId(self.identifiers.new()), title, language, page_count, author)
        if isinstance(book, Rejected):
            return book
        # No unit of work is open while the catalogue answers: it may take 10 seconds.
        cover = await self.fetch_cover(cover_id)
        if cover is not None:
            book = replace(book, has_cover=True)
        async with self.database.begin() as work:
            await work.books.add(book, self.clock.now(), cover)
        return book

    async def fetch_cover(self, cover_id: str | None) -> Cover | None:
        """The cover of the candidate, or none: a missing picture stops nobody adding a book."""
        if cover_id is None:
            return None
        answer = await self.catalogue.cover(cover_id)
        return None if isinstance(answer, Rejected) else answer

    async def list_all(self) -> Sequence[Book]:
        async with self.database.begin() as work:
            return await work.books.list_all()
