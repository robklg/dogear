"""Books: the works that readers read."""

from dataclasses import dataclass
from typing import Literal, NewType

from dogear_domain.identifiers import BookId
from dogear_domain.language import Language, LanguageRejection, parse_language
from dogear_domain.rejection import Rejected

TITLE_MAX_LENGTH = 200
PAGE_COUNT_MAX = 100_000

BookTitle = NewType("BookTitle", str)
PageCount = NewType("PageCount", int)
type BookRejection = (
    Literal["book_title_blank", "book_title_too_long", "book_page_count_out_of_range"]
    | LanguageRejection
)


@dataclass(frozen=True, slots=True)
class Book:
    id: BookId
    title: BookTitle
    language: Language
    page_count: PageCount | None


def new_book(
    book_id: BookId, title: str, language: str, page_count: int | None
) -> Book | Rejected[BookRejection]:
    stripped = title.strip()
    if not stripped:
        return Rejected("book_title_blank")
    if len(stripped) > TITLE_MAX_LENGTH:
        return Rejected("book_title_too_long")
    parsed = parse_language(language)
    if isinstance(parsed, Rejected):
        return parsed
    if page_count is None:
        return Book(id=book_id, title=BookTitle(stripped), language=parsed, page_count=None)
    if not 1 <= page_count <= PAGE_COUNT_MAX:
        return Rejected("book_page_count_out_of_range")
    return Book(
        id=book_id, title=BookTitle(stripped), language=parsed, page_count=PageCount(page_count)
    )
