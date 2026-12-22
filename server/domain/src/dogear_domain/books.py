"""Books: the works that readers read."""

from dataclasses import dataclass
from typing import Literal, NewType

from dogear_domain.identifiers import BookId
from dogear_domain.language import Language, LanguageRejection, parse_language
from dogear_domain.rejection import Rejected

TITLE_MAX_LENGTH = 200
AUTHOR_MAX_LENGTH = 200
SEARCH_MAX_LENGTH = 200
PAGE_COUNT_MAX = 100_000
SEARCH_PAGES = 10
COVER_MAX_BYTES = 1024 * 1024
JPEG_SIGNATURE = b"\xff\xd8\xff"

BookTitle = NewType("BookTitle", str)
Author = NewType("Author", str)
PageCount = NewType("PageCount", int)
SearchText = NewType("SearchText", str)
Cover = NewType("Cover", bytes)
type BookRejection = (
    Literal[
        "book_title_blank",
        "book_title_too_long",
        "book_author_too_long",
        "book_page_count_out_of_range",
    ]
    | LanguageRejection
)
type SearchRejection = (
    Literal[
        "book_search_blank",
        "book_search_too_long",
        "book_search_page_out_of_range",
        "book_search_author_too_long",
    ]
    | LanguageRejection
)
type CoverFormatRejection = Literal["cover_unusable"]


@dataclass(frozen=True, slots=True)
class Book:
    id: BookId
    title: BookTitle
    language: Language
    page_count: PageCount | None
    author: Author | None = None
    has_cover: bool = False


def new_book(
    book_id: BookId,
    title: str,
    language: str,
    page_count: int | None,
    author: str | None = None,
) -> Book | Rejected[BookRejection]:
    stripped = title.strip()
    if not stripped:
        return Rejected("book_title_blank")
    if len(stripped) > TITLE_MAX_LENGTH:
        return Rejected("book_title_too_long")
    named = (author or "").strip()
    if len(named) > AUTHOR_MAX_LENGTH:
        return Rejected("book_author_too_long")
    parsed = parse_language(language)
    if isinstance(parsed, Rejected):
        return parsed
    if page_count is not None and not 1 <= page_count <= PAGE_COUNT_MAX:
        return Rejected("book_page_count_out_of_range")
    return Book(
        id=book_id,
        title=BookTitle(stripped),
        language=parsed,
        page_count=None if page_count is None else PageCount(page_count),
        author=Author(named) if named else None,
    )


def new_search_text(text: str) -> SearchText | Rejected[SearchRejection]:
    stripped = text.strip()
    if not stripped:
        return Rejected("book_search_blank")
    if len(stripped) > SEARCH_MAX_LENGTH:
        return Rejected("book_search_too_long")
    return SearchText(stripped)


@dataclass(frozen=True, slots=True)
class Search:
    """What a catalogue is asked: a text, optionally a language and an author, and a page."""

    text: SearchText
    language: Language | None
    author: str | None
    page: int


def new_search(
    text: str, language: str | None, author: str | None, page: int
) -> Search | Rejected[SearchRejection]:
    searched = new_search_text(text)
    if isinstance(searched, Rejected):
        return searched
    if not 1 <= page <= SEARCH_PAGES:
        return Rejected("book_search_page_out_of_range")
    named = (author or "").strip()
    if len(named) > AUTHOR_MAX_LENGTH:
        return Rejected("book_search_author_too_long")
    parsed = None if language is None else parse_language(language)
    if isinstance(parsed, Rejected):
        return parsed
    return Search(text=searched, language=parsed, author=named or None, page=page)


def new_cover(data: bytes) -> Cover | Rejected[CoverFormatRejection]:
    """A cover is a JPEG of at most 1 MiB. Nothing else is shown to a reader."""
    if len(data) > COVER_MAX_BYTES or not data.startswith(JPEG_SIGNATURE):
        return Rejected("cover_unusable")
    return Cover(data)
