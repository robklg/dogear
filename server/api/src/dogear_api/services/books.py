"""The books of the household."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import override
from uuid import UUID

from fastapi.responses import Response

from dogear_api import models
from dogear_api.server import HTTPResult
from dogear_api.server.services import BooksService
from dogear_api.services.photos import decoded
from dogear_api.services.problems import NOT_FOUND, refused
from dogear_application.books import BookDetails, BookUseCases
from dogear_application.ports import Candidate
from dogear_domain.accounts import Account
from dogear_domain.books import Book, Cover, Recognition
from dogear_domain.identifiers import BookId
from dogear_domain.rejection import Rejected

# The cover of a book never changes, and it is the property of one household.
COVER_HEADERS = {
    "Cache-Control": "private, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
}


def book_model(book: Book, belongs_to: Sequence[str] | None = None) -> models.Book:
    """A field without a value is left out of the answer, as the HTTP contract says."""
    fields: dict[str, object] = {
        "id": book.id,
        "title": book.title,
        "language": book.language,
        "hasCover": book.has_cover,
    }
    if book.author is not None:
        fields["author"] = book.author
    if book.page_count is not None:
        fields["pageCount"] = book.page_count
    # An empty list is a value: nobody has the book any more.
    if belongs_to is not None:
        fields["belongsTo"] = list(belongs_to)
    return models.Book.model_validate(fields)


def candidate_model(candidate: Candidate) -> models.Candidate:
    fields: dict[str, object] = {
        "title": candidate.title,
        "authors": list(candidate.authors),
        "otherPageCounts": list(candidate.other_page_counts),
    }
    if candidate.author is not None:
        fields["author"] = candidate.author
    if candidate.language is not None:
        fields["language"] = candidate.language
    if candidate.page_count is not None:
        fields["pageCount"] = candidate.page_count
    if candidate.translator is not None:
        fields["translator"] = candidate.translator
    if candidate.publisher is not None:
        fields["publisher"] = candidate.publisher
    if candidate.year is not None:
        fields["year"] = candidate.year
    if candidate.cover_id is not None:
        fields["coverId"] = candidate.cover_id
    return models.Candidate.model_validate(fields)


def recognition_model(recognition: Recognition) -> models.Recognition:
    fields: dict[str, object] = {}
    if recognition.title is not None:
        fields["title"] = recognition.title
    if recognition.author is not None:
        fields["author"] = recognition.author
    if recognition.translator is not None:
        fields["translator"] = recognition.translator
    if recognition.isbn is not None:
        fields["isbn"] = recognition.isbn
    if recognition.language is not None:
        fields["language"] = recognition.language
    return models.Recognition.model_validate(fields)


def cover_response(cover: Cover) -> Response:
    return Response(content=cover, media_type="image/jpeg", headers=COVER_HEADERS)


@dataclass(frozen=True, slots=True)
class Books(BooksService[Account]):
    use_cases: BookUseCases

    @override
    async def list_books(
        self, *, principal: Account
    ) -> models.BookList | HTTPResult[models.BookList | models.Problem] | Response:
        listed = await self.use_cases.list_all(principal)
        return models.BookList(books=[book_model(each.book, each.belongs_to) for each in listed])

    @override
    async def add_book(
        self, *, principal: Account, body: models.NewBook
    ) -> models.Book | HTTPResult[models.Book | models.Problem] | Response:
        # The generated model reads a null as a field that is left out. The HTTP
        # contract allows no null for an optional property.
        nulls = {name for name in body.model_fields_set if getattr(body, name) is None}
        if nulls:
            return refused("request_malformed")
        cover_of = None if body.coverOfBook is None else BookId(body.coverOfBook)
        details = BookDetails(body.author, body.coverId, cover_of)
        book = await self.use_cases.add(
            principal.id, body.title, body.language, body.pageCount, details
        )
        if isinstance(book, Rejected):
            return refused(book.code)
        return HTTPResult(201, book_model(book))

    @override
    async def delete_book(
        self, *, principal: Account, bookId: UUID
    ) -> HTTPResult[models.Problem | models.Fault] | Response | None:
        refusal = await self.use_cases.delete(principal, BookId(bookId))
        if refusal is None:
            return None
        if refusal.code == "book_unknown":
            # The book is what the URL names. For a start of a reading session it is content.
            return HTTPResult(NOT_FOUND, models.Problem(code=refusal.code))
        return refused(refusal.code)

    @override
    async def get_book_cover(
        self, *, principal: Account, bookId: UUID
    ) -> bytes | HTTPResult[bytes | models.Problem | models.Fault] | Response:
        cover = await self.use_cases.stored_cover(principal, BookId(bookId))
        if isinstance(cover, Rejected):
            return refused(cover.code)
        return cover_response(cover)

    @override
    async def search_books(
        self, *, principal: Account, body: models.BookSearch
    ) -> (
        models.CandidateList
        | HTTPResult[models.CandidateList | models.Problem | models.Fault]
        | Response
    ):
        nulls = {name for name in body.model_fields_set if getattr(body, name) is None}
        if nulls:
            return refused("request_malformed")
        found = await self.use_cases.search(
            body.text, body.language, body.author, 1 if body.page is None else body.page
        )
        if isinstance(found, Rejected):
            return refused(found.code)
        return models.CandidateList(
            candidates=[candidate_model(each) for each in found.candidates], more=found.more
        )

    @override
    async def get_catalogue_cover(
        self, *, principal: Account, coverId: str
    ) -> bytes | HTTPResult[bytes | models.Problem | models.Fault] | Response:
        cover = await self.use_cases.catalogue_cover(coverId)
        if isinstance(cover, Rejected):
            return refused(cover.code)
        return cover_response(cover)

    @override
    async def recognise_book_photo(
        self, *, principal: Account, body: models.BookPhoto
    ) -> (
        models.Recognition
        | HTTPResult[models.Recognition | models.Problem | models.Fault]
        | Response
    ):
        content = decoded(body.photo, body.mediaType)
        if content is None:
            return refused("book_photo_malformed")
        recognised = await self.use_cases.recognise_photo(content)
        if isinstance(recognised, Rejected):
            return refused(recognised.code)
        return recognition_model(recognised)

    @override
    async def recognise_text(
        self, *, principal: Account, body: models.RecognitionText
    ) -> (
        models.Recognition
        | HTTPResult[models.Recognition | models.Problem | models.Fault]
        | Response
    ):
        recognised = await self.use_cases.recognise_text(body.text)
        if isinstance(recognised, Rejected):
            return refused(recognised.code)
        return recognition_model(recognised)
