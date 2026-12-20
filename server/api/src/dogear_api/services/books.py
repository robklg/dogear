"""The books of the household."""

from dataclasses import dataclass
from typing import override

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import BooksService
from dogear_api.services.problems import refused
from dogear_application.books import BookUseCases
from dogear_domain.accounts import Account
from dogear_domain.books import Book
from dogear_domain.rejection import Rejected


def book_model(book: Book) -> models.Book:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    if book.page_count is None:
        return models.Book(id=book.id, title=book.title, language=book.language)
    return models.Book(
        id=book.id, title=book.title, language=book.language, pageCount=book.page_count
    )


@dataclass(frozen=True, slots=True)
class Books(BooksService[Account]):
    use_cases: BookUseCases

    @override
    async def list_books(
        self, *, principal: Account
    ) -> models.BookList | HTTPResult[models.BookList | models.Problem] | Response:
        books = await self.use_cases.list_all()
        return models.BookList(books=[book_model(book) for book in books])

    @override
    async def add_book(
        self, *, principal: Account, body: models.NewBook
    ) -> models.Book | HTTPResult[models.Book | models.Problem] | Response:
        # The generated model reads a null as a field that is left out. The HTTP
        # contract allows no null for the page count.
        if "pageCount" in body.model_fields_set and body.pageCount is None:
            return refused("request_malformed")
        book = await self.use_cases.add(body.title, body.language, body.pageCount)
        if isinstance(book, Rejected):
            return refused(book.code)
        return HTTPResult(201, book_model(book))
