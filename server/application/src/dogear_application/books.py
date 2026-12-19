"""Adding and listing the books of the household."""

from collections.abc import Sequence
from dataclasses import dataclass

from dogear_application.ports import Clock, Database, Identifiers
from dogear_domain.books import Book, BookRejection, new_book
from dogear_domain.identifiers import BookId
from dogear_domain.rejection import Rejected


@dataclass(frozen=True, slots=True)
class BookUseCases:
    database: Database
    identifiers: Identifiers
    clock: Clock

    async def add(
        self, title: str, language: str, page_count: int | None
    ) -> Book | Rejected[BookRejection]:
        book = new_book(BookId(self.identifiers.new()), title, language, page_count)
        if isinstance(book, Rejected):
            return book
        async with self.database.begin() as work:
            await work.books.add(book, self.clock.now())
        return book

    async def list_all(self) -> Sequence[Book]:
        async with self.database.begin() as work:
            return await work.books.list_all()
