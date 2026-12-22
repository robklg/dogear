"""Books: the works that readers read."""

import re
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
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PHOTO_MAX_BYTES = 2 * 1024 * 1024
ISBN_10_LENGTH = 10
ISBN_13_LENGTH = 13
YEAR_MIN = 1000
# A year stands alone: it is not part of a longer number.
YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")


def year_of(text: str | None, latest: int) -> int | None:
    """The first four-digit number of a date, when it lies between the year 1000 and `latest`.

    A catalogue writes a date as "2012", "March 2012" or "c1999". The latest year
    is an argument, because the domain does not read the clock.
    """
    found = YEAR.search(text or "")
    if found is None:
        return None
    year = int(found.group())
    return year if YEAR_MIN <= year <= latest else None


def publisher_of(name: str | None) -> str | None:
    """A publisher as a catalogue names it, or none when it is blank or too long."""
    named = (name or "").strip()
    return named if named and len(named) <= AUTHOR_MAX_LENGTH else None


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
type PhotoMediaType = Literal["image/jpeg", "image/png", "image/webp"]
type PhotoRejection = Literal["book_photo_too_large", "book_photo_malformed"]
type RecognitionRejection = Literal["book_not_recognised"]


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


@dataclass(frozen=True, slots=True)
class Photo:
    """A photo of a book cover, as one of the formats that the LLM reads."""

    content: bytes
    media_type: PhotoMediaType


def media_type_of(content: bytes) -> PhotoMediaType | None:
    if content.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    if content.startswith(PNG_SIGNATURE):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def new_photo(content: bytes) -> Photo | Rejected[PhotoRejection]:
    """A photo is a JPEG, a PNG or a WebP of at most 2 MiB. The size is checked first."""
    if len(content) > PHOTO_MAX_BYTES:
        return Rejected("book_photo_too_large")
    media_type = media_type_of(content)
    if media_type is None:
        return Rejected("book_photo_malformed")
    return Photo(content=content, media_type=media_type)


@dataclass(frozen=True, slots=True)
class Recognition:
    """What an LLM reads of a book. A part that is unreadable or out of bounds is missing."""

    title: BookTitle | None
    author: Author | None
    isbn: str | None
    language: Language | None
    translator: Author | None = None


def valid_isbn(isbn: str) -> str | None:
    """The ISBN-10 or ISBN-13 without hyphens and spaces, when its check digit is right."""
    digits = isbn.replace("-", "").replace(" ", "").upper()
    if len(digits) == ISBN_10_LENGTH:
        body, check = digits[:-1], digits[-1]
        if not body.isdecimal() or not (check.isdecimal() or check == "X"):
            return None
        total = sum((ISBN_10_LENGTH - place) * int(digit) for place, digit in enumerate(body))
        total += 10 if check == "X" else int(check)
        return digits if total % 11 == 0 else None
    if len(digits) == ISBN_13_LENGTH and digits.isdecimal():
        total = sum(int(digit) * (3 if place % 2 else 1) for place, digit in enumerate(digits))
        return digits if total % 10 == 0 else None
    return None


def new_recognition(
    title: str | None,
    author: str | None,
    isbn: str | None,
    language: str | None,
    translator: str | None = None,
) -> Recognition | Rejected[RecognitionRejection]:
    named = (title or "").strip()
    written = (author or "").strip()
    translated = (translator or "").strip()
    parsed = None if language is None else parse_language(language)
    kept_isbn = None if isbn is None else valid_isbn(isbn)
    kept_title = BookTitle(named) if named and len(named) <= TITLE_MAX_LENGTH else None
    if kept_title is None and kept_isbn is None:
        return Rejected("book_not_recognised")
    return Recognition(
        title=kept_title,
        author=Author(written) if written and len(written) <= AUTHOR_MAX_LENGTH else None,
        isbn=kept_isbn,
        language=None if parsed is None or isinstance(parsed, Rejected) else parsed,
        translator=(
            Author(translated) if translated and len(translated) <= AUTHOR_MAX_LENGTH else None
        ),
    )
