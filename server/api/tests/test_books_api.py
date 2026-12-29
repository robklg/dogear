import base64
import json
import logging
from collections.abc import AsyncIterator

import httpx
import pytest

from dogear_adapters.fakes import ScriptedCatalogue, ScriptedRecogniser
from dogear_adapters.fallback_catalogue import FallbackCatalogue
from dogear_adapters.google_books import GoogleBooksCatalogue
from dogear_adapters.no_catalogue import NoCatalogue
from dogear_adapters.open_library import OpenLibraryCatalogue
from dogear_adapters.recent_covers import RecentCovers
from dogear_api import models
from dogear_api.composition import (
    BOOK_CATALOGUE_VARIABLE,
    FALLBACK_CATALOGUE_VARIABLE,
    GOOGLE_BOOKS_KEY_VARIABLE,
    ConfigurationError,
    catalogue_from,
    production,
)
from dogear_application.ports import Candidate, CoverRejection
from dogear_domain.books import (
    Author,
    BookTitle,
    Cover,
    Recognition,
    Search,
    SearchText,
)
from dogear_domain.language import Language
from dogear_domain.photo import PHOTO_MAX_BYTES, Photo
from dogear_domain.rejection import Rejected
from dogear_logs.lines import JsonLines

FOX = Candidate(
    title="The Fox and the Crow",
    author="Aesop",
    authors=("Aesop",),
    language=Language("en"),
    page_count=48,
    other_page_counts=(52,),
    cover_id="8461797",
)
PICTURE = Cover(b"\xff\xd8\xff\xe0 a picture of a fox")
CACHE = "private, max-age=31536000, immutable"
NEW_BOOK = {"title": "The Fox and the Crow", "language": "en", "author": " Aesop "}


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


@pytest.mark.requirement("BOOK-003")
async def test_a_search_answers_with_the_candidates(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX, Candidate(title="De vos en de raaf")]

    response = await reader.post("/book-searches", json={"text": " fox "})

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "candidates": [
            {
                "title": "The Fox and the Crow",
                "author": "Aesop",
                "authors": ["Aesop"],
                "language": "en",
                "pageCount": 48,
                "otherPageCounts": [52],
                "coverId": "8461797",
            },
            {"title": "De vos en de raaf", "authors": [], "otherPageCounts": []},
        ],
        "more": False,
    }
    assert catalogue.searched == [Search(SearchText("fox"), None, None, 1)]


@pytest.mark.requirement("BOOK-003")
async def test_a_search_without_a_match_answers_with_no_candidates(
    reader: httpx.AsyncClient,
) -> None:
    response = await reader.post("/book-searches", json={"text": "fox"})

    assert (response.status_code, response.json()) == (200, {"candidates": [], "more": False})


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("text", "code"), [("  ", "book_search_blank"), ("a" * 201, "book_search_too_long")]
)
async def test_a_search_that_is_refused_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, text: str, code: str
) -> None:
    response = await reader.post("/book-searches", json={"text": text})

    assert (response.status_code, problem(response)) == (422, code)


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"page": 0}, "book_search_page_out_of_range"),
        ({"page": 11}, "book_search_page_out_of_range"),
        ({"author": "a" * 201}, "book_search_author_too_long"),
        ({"language": "dut"}, "language_malformed"),
        ({"page": None}, "request_malformed"),
    ],
)
async def test_a_search_with_a_wrong_filter_is_refused_with_a_code(
    reader: httpx.AsyncClient, body: dict[str, object], code: str
) -> None:
    response = await reader.post("/book-searches", json={"text": "fox", **body})

    assert (response.status_code, problem(response)) == (422, code)


@pytest.mark.requirement("BOOK-008")
async def test_a_search_passes_its_language_author_and_page_on(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [FOX]
    catalogue.more = True

    response = await reader.post(
        "/book-searches", json={"text": "fox", "language": "en", "author": "Aesop", "page": 2}
    )

    assert response.status_code == httpx.codes.OK
    assert response.json()["more"] is True
    assert catalogue.searched == [Search(SearchText("fox"), Language("en"), "Aesop", 2)]


@pytest.mark.requirement("BOOK-004")
async def test_an_outage_of_the_catalogue_answers_a_search_with_503(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = Rejected("book_catalogue_unavailable")

    response = await reader.post("/book-searches", json={"text": "fox"})

    assert (response.status_code, problem(response)) == (503, "book_catalogue_unavailable")


async def test_the_cover_of_a_candidate_is_an_image_that_a_browser_may_keep(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = PICTURE

    response = await reader.get("/catalogue-covers/8461797")

    assert response.status_code == httpx.codes.OK
    assert response.content == PICTURE
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == CACHE
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [
        (Rejected("book_cover_unknown"), 404, "book_cover_unknown"),
        (Rejected("book_catalogue_unavailable"), 503, "book_catalogue_unavailable"),
    ],
)
async def test_the_cover_of_a_candidate_that_the_catalogue_does_not_give_is_refused(
    reader: httpx.AsyncClient,
    catalogue: ScriptedCatalogue,
    answer: Rejected[CoverRejection],
    status: int,
    code: str,
) -> None:
    catalogue.covers["8461797"] = answer

    response = await reader.get("/catalogue-covers/8461797")

    assert (response.status_code, problem(response)) == (status, code)


@pytest.mark.parametrize("cover_id", ["x", "1234567890123", "-1"])
async def test_an_identifier_of_a_cover_outside_the_contract_is_malformed(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue, cover_id: str
) -> None:
    response = await reader.get(f"/catalogue-covers/{cover_id}")

    assert (response.status_code, problem(response)) == (422, "request_malformed")
    assert catalogue.asked_covers == []


@pytest.mark.requirement("BOOK-005")
async def test_a_book_added_with_the_cover_of_a_candidate_keeps_the_cover(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = PICTURE

    added = await reader.post("/books", json={**NEW_BOOK, "coverId": "8461797"})
    listed = await reader.get("/books")

    book = models.Book.model_validate_json(added.content)
    assert added.status_code == httpx.codes.CREATED
    assert (book.author, book.hasCover) == ("Aesop", True)
    assert models.BookList.model_validate_json(listed.content).books == [book]
    stored = await reader.get(f"/books/{book.id}/cover")
    assert stored.content == PICTURE
    assert stored.headers["content-type"] == "image/jpeg"
    assert stored.headers["cache-control"] == CACHE
    assert stored.headers["x-content-type-options"] == "nosniff"


@pytest.mark.requirement("BOOK-005")
async def test_a_book_is_added_without_the_cover_that_the_catalogue_does_not_give(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = Rejected("book_catalogue_unavailable")

    added = await reader.post("/books", json={**NEW_BOOK, "coverId": "8461797"})

    book = models.Book.model_validate_json(added.content)
    assert added.status_code == httpx.codes.CREATED
    assert book.hasCover is False
    response = await reader.get(f"/books/{book.id}/cover")
    assert (response.status_code, problem(response)) == (404, "book_cover_unknown")


@pytest.mark.requirement("BOOK-005")
async def test_a_book_added_with_the_cover_of_another_book_keeps_it(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.covers["8461797"] = PICTURE
    first = await reader.post("/books", json={**NEW_BOOK, "coverId": "8461797"})
    other = models.Book.model_validate_json(first.content)
    catalogue.asked_covers.clear()

    added = await reader.post(
        "/books", json={**NEW_BOOK, "coverId": "1", "coverOfBook": str(other.id)}
    )

    book = models.Book.model_validate_json(added.content)
    assert (added.status_code, book.hasCover) == (httpx.codes.CREATED, True)
    assert (await reader.get(f"/books/{book.id}/cover")).content == PICTURE
    assert catalogue.asked_covers == []


async def test_a_book_without_an_author_leaves_the_field_out(reader: httpx.AsyncClient) -> None:
    response = await reader.post("/books", json={"title": "De vos en de raaf", "language": "nl"})

    assert "author" not in response.text
    assert response.json()["hasCover"] is False


async def test_the_cover_of_an_unknown_book_is_unknown(reader: httpx.AsyncClient) -> None:
    response = await reader.get("/books/018f4e9a-8c2d-7d4f-8e3b-6f7a8b9c0d1e/cover")

    assert (response.status_code, problem(response)) == (404, "book_cover_unknown")


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({**NEW_BOOK, "author": "a" * 201}, "book_author_too_long"),
        ({**NEW_BOOK, "author": None}, "request_malformed"),
        ({**NEW_BOOK, "coverId": None}, "request_malformed"),
        ({**NEW_BOOK, "coverId": "x"}, "request_malformed"),
        ({**NEW_BOOK, "coverOfBook": None}, "request_malformed"),
        ({**NEW_BOOK, "coverOfBook": "x"}, "request_malformed"),
    ],
)
async def test_a_refused_author_or_cover_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, body: dict[str, str | None], code: str
) -> None:
    response = await reader.post("/books", json=body)

    assert (response.status_code, problem(response)) == (422, code)


OPEN_LIBRARY = {BOOK_CATALOGUE_VARIABLE: "open_library", FALLBACK_CATALOGUE_VARIABLE: "none"}
WITH_GOOGLE_BOOKS = {
    BOOK_CATALOGUE_VARIABLE: "open_library",
    FALLBACK_CATALOGUE_VARIABLE: "google_books",
    GOOGLE_BOOKS_KEY_VARIABLE: "the-key",
}


@pytest.mark.requirement("BOOK-006")
@pytest.mark.parametrize(
    "environment",
    [
        {FALLBACK_CATALOGUE_VARIABLE: "none"},
        {BOOK_CATALOGUE_VARIABLE: "", FALLBACK_CATALOGUE_VARIABLE: "none"},
        {BOOK_CATALOGUE_VARIABLE: "unheard-of", FALLBACK_CATALOGUE_VARIABLE: "none"},
    ],
)
def test_a_core_server_without_a_known_catalogue_does_not_start(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError, match=BOOK_CATALOGUE_VARIABLE):
        _ = catalogue_from(environment)


@pytest.mark.requirement("BOOK-006")
def test_the_catalogue_is_chosen_by_its_name() -> None:
    chosen, client = catalogue_from(OPEN_LIBRARY)
    assert isinstance(chosen, RecentCovers)
    assert isinstance(chosen.catalogue, OpenLibraryCatalogue)
    assert client is not None

    chosen, client = catalogue_from({**OPEN_LIBRARY, BOOK_CATALOGUE_VARIABLE: "none"})
    assert isinstance(chosen, NoCatalogue)
    assert client is None


@pytest.mark.requirement("BOOK-014")
def test_no_catalogue_means_no_client_even_with_a_fallback_catalogue_named() -> None:
    chosen, client = catalogue_from(
        {
            BOOK_CATALOGUE_VARIABLE: "none",
            FALLBACK_CATALOGUE_VARIABLE: "google_books",
            GOOGLE_BOOKS_KEY_VARIABLE: "a-key",
        }
    )

    assert isinstance(chosen, NoCatalogue)
    assert client is None


@pytest.mark.requirement("BOOK-014")
@pytest.mark.parametrize(
    "environment",
    [
        {BOOK_CATALOGUE_VARIABLE: "open_library"},
        {BOOK_CATALOGUE_VARIABLE: "open_library", FALLBACK_CATALOGUE_VARIABLE: ""},
        {BOOK_CATALOGUE_VARIABLE: "open_library", FALLBACK_CATALOGUE_VARIABLE: "unheard-of"},
        {BOOK_CATALOGUE_VARIABLE: "none"},
        {
            BOOK_CATALOGUE_VARIABLE: "open_library",
            FALLBACK_CATALOGUE_VARIABLE: "google_books",
        },
        {
            BOOK_CATALOGUE_VARIABLE: "open_library",
            FALLBACK_CATALOGUE_VARIABLE: "google_books",
            GOOGLE_BOOKS_KEY_VARIABLE: "",
        },
    ],
)
def test_a_core_server_without_a_known_fallback_catalogue_does_not_start(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError, match=r"DOGEAR_FALLBACK_CATALOGUE|GOOGLE_BOOKS_API_KEY"):
        _ = catalogue_from(environment)


@pytest.mark.requirement("BOOK-014")
def test_the_fallback_catalogue_is_chosen_by_its_name() -> None:
    chosen, client = catalogue_from(WITH_GOOGLE_BOOKS)
    assert isinstance(chosen, RecentCovers)
    assert isinstance(chosen.catalogue, FallbackCatalogue)
    assert isinstance(chosen.catalogue.primary, OpenLibraryCatalogue)
    assert isinstance(chosen.catalogue.fallback, GoogleBooksCatalogue)
    assert client is not None

    chosen, _ = catalogue_from(OPEN_LIBRARY)
    assert isinstance(chosen, RecentCovers)
    assert isinstance(chosen.catalogue, OpenLibraryCatalogue)


@pytest.mark.requirement("BOOK-006")
@pytest.mark.requirement("BOOK-014")
def test_the_core_server_process_reads_the_catalogue_from_its_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOGEAR_DATABASE_URL", "postgresql+psycopg://dogear@localhost/dogear")
    monkeypatch.setenv("DOGEAR_WORKER_URL", "http://localhost:8001")
    monkeypatch.delenv(BOOK_CATALOGUE_VARIABLE, raising=False)
    monkeypatch.delenv(FALLBACK_CATALOGUE_VARIABLE, raising=False)
    with pytest.raises(ConfigurationError):
        _ = production()

    monkeypatch.setenv(BOOK_CATALOGUE_VARIABLE, "none")
    with pytest.raises(ConfigurationError):
        _ = production()

    monkeypatch.setenv(FALLBACK_CATALOGUE_VARIABLE, "none")
    assert production().wiring.catalogue is not None


OWLS = Recognition(
    title=BookTitle("A Tale of Three Owls"),
    author=Author("Ada Quill"),
    isbn=None,
    language=Language("en"),
    translator=Author("Eve Reed"),
)
PHOTO = b"\xff\xd8\xff\xe0 a distinctive photo of a cover"


def photo_body(content: bytes, media_type: str = "image/jpeg") -> dict[str, str]:
    return {"photo": base64.b64encode(content).decode(), "mediaType": media_type}


@pytest.mark.requirement("BOOK-010")
async def test_a_photo_answers_with_the_recognition_and_leaves_out_what_is_missing(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = OWLS

    response = await reader.post("/books/photo-recognitions", json=photo_body(PHOTO))

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "title": "A Tale of Three Owls",
        "author": "Ada Quill",
        "translator": "Eve Reed",
        "language": "en",
    }
    assert recogniser.photos == [Photo(content=PHOTO, media_type="image/jpeg")]


@pytest.mark.requirement("BOOK-010")
async def test_a_photo_of_the_bound_size_is_read_and_one_byte_more_is_too_large(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = OWLS
    at_bound = PHOTO + bytes(PHOTO_MAX_BYTES - len(PHOTO))

    allowed = await reader.post("/books/photo-recognitions", json=photo_body(at_bound))
    refused = await reader.post("/books/photo-recognitions", json=photo_body(at_bound + b"0"))

    assert allowed.status_code == httpx.codes.OK
    assert refused.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(refused) == "book_photo_too_large"
    assert len(recogniser.photos) == 1


@pytest.mark.requirement("BOOK-010")
async def test_a_body_over_the_cap_is_refused_by_its_declared_length(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    large = json.dumps(photo_body(bytes(PHOTO_MAX_BYTES * 2)))

    response = await reader.post(
        "/books/photo-recognitions", content=large, headers={"content-type": "application/json"}
    )

    assert problem(response) == "book_photo_too_large"
    assert recogniser.photos == []


@pytest.mark.requirement("BOOK-010")
async def test_a_body_over_the_cap_is_refused_while_it_streams(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    async def body() -> AsyncIterator[bytes]:
        for _ in range(100):
            yield b"a" * (PHOTO_MAX_BYTES // 10)

    response = await reader.post(
        "/books/photo-recognitions", content=body(), headers={"content-type": "application/json"}
    )

    assert problem(response) == "book_photo_too_large"
    assert recogniser.photos == []


@pytest.mark.requirement("BOOK-010")
@pytest.mark.parametrize(
    "body",
    [
        photo_body(b"GIF89a...."),
        photo_body(PHOTO, "image/gif"),
        photo_body(b""),
        {"photo": "not base64 !!", "mediaType": "image/jpeg"},
    ],
)
async def test_a_photo_that_cannot_be_read_as_one_is_refused_as_malformed(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser, body: dict[str, str]
) -> None:
    response = await reader.post("/books/photo-recognitions", json=body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == "book_photo_malformed"
    assert recogniser.photos == []


@pytest.mark.requirement("BOOK-010")
async def test_a_photo_without_a_sign_in_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.post("/books/photo-recognitions", json=photo_body(PHOTO))

    assert response.status_code == httpx.codes.UNAUTHORIZED
    assert problem(response) == "not_signed_in"


@pytest.mark.requirement("BOOK-010")
async def test_a_recogniser_that_is_unavailable_answers_503(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_recognition_unavailable")

    response = await reader.post("/books/photo-recognitions", json=photo_body(PHOTO))

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert problem(response) == "book_recognition_unavailable"


@pytest.mark.requirement("BOOK-012")
async def test_a_photo_that_names_no_book_is_refused(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_not_recognised")

    response = await reader.post("/books/photo-recognitions", json=photo_body(PHOTO))

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == "book_not_recognised"


@pytest.mark.requirement("PRIV-005")
async def test_the_request_log_of_a_photo_holds_no_byte_of_it(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser, caplog: pytest.LogCaptureFixture
) -> None:
    recogniser.answer = OWLS
    caplog.set_level(logging.DEBUG)

    _ = await reader.post("/books/photo-recognitions", json=photo_body(PHOTO))

    written = "".join(JsonLines().format(record) for record in caplog.records)
    assert "photo-recognitions" in written
    assert PHOTO.decode("latin-1") not in written
    assert photo_body(PHOTO)["photo"] not in written
    assert "distinctive" not in written


@pytest.mark.requirement("BOOK-011")
async def test_a_text_answers_with_the_recognition(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = OWLS

    response = await reader.post("/text-recognitions", json={"text": " owls by quill "})

    assert response.status_code == httpx.codes.OK
    assert response.json() == {
        "title": "A Tale of Three Owls",
        "author": "Ada Quill",
        "translator": "Eve Reed",
        "language": "en",
    }
    assert recogniser.texts == [SearchText("owls by quill")]


@pytest.mark.requirement("BOOK-011")
@pytest.mark.parametrize(
    ("text", "code"), [("  ", "book_search_blank"), ("a" * 201, "book_search_too_long")]
)
async def test_a_text_that_is_refused_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser, text: str, code: str
) -> None:
    response = await reader.post("/text-recognitions", json={"text": text})

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == code
    assert recogniser.texts == []


@pytest.mark.requirement("BOOK-012")
async def test_a_text_that_names_no_book_is_refused(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_not_recognised")

    response = await reader.post("/text-recognitions", json={"text": "owls"})

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == "book_not_recognised"


@pytest.mark.requirement("BOOK-011")
async def test_a_text_is_refused_with_503_while_the_recogniser_is_unavailable(
    reader: httpx.AsyncClient, recogniser: ScriptedRecogniser
) -> None:
    recogniser.answer = Rejected("book_recognition_unavailable")

    response = await reader.post("/text-recognitions", json={"text": "owls"})

    assert response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    assert problem(response) == "book_recognition_unavailable"


async def test_a_text_without_a_sign_in_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.post("/text-recognitions", json={"text": "owls"})

    assert response.status_code == httpx.codes.UNAUTHORIZED


@pytest.mark.requirement("BOOK-015")
async def test_a_candidate_names_its_publisher_and_year_where_known(
    reader: httpx.AsyncClient, catalogue: ScriptedCatalogue
) -> None:
    catalogue.candidates = [
        Candidate(title="With", publisher="Athenaeum", year=2012),
        Candidate(title="Without"),
    ]

    response = await reader.post("/book-searches", json={"text": "fox"})

    with_edition, without = models.CandidateList.model_validate_json(response.content).candidates
    assert (with_edition.publisher, with_edition.year) == ("Athenaeum", 2012)
    assert (without.publisher, without.year) == (None, None)
