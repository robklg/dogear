import httpx
import pytest

from dogear_adapters.fakes import ScriptedCatalogue
from dogear_adapters.no_catalogue import NoCatalogue
from dogear_adapters.open_library import OpenLibraryCatalogue
from dogear_adapters.recent_covers import RecentCovers
from dogear_api import models
from dogear_api.composition import (
    BOOK_CATALOGUE_VARIABLE,
    ConfigurationError,
    catalogue_from,
    production,
)
from dogear_application.ports import Candidate, CoverRejection
from dogear_domain.books import Cover, Search, SearchText
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected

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
    ],
)
async def test_a_refused_author_or_cover_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, body: dict[str, str | None], code: str
) -> None:
    response = await reader.post("/books", json=body)

    assert (response.status_code, problem(response)) == (422, code)


@pytest.mark.requirement("BOOK-006")
@pytest.mark.parametrize(
    "environment", [{}, {BOOK_CATALOGUE_VARIABLE: ""}, {BOOK_CATALOGUE_VARIABLE: "unheard-of"}]
)
def test_a_core_server_without_a_known_catalogue_does_not_start(
    environment: dict[str, str],
) -> None:
    with pytest.raises(ConfigurationError, match=BOOK_CATALOGUE_VARIABLE):
        _ = catalogue_from(environment)


@pytest.mark.requirement("BOOK-006")
def test_the_catalogue_is_chosen_by_its_name() -> None:
    chosen, client = catalogue_from({BOOK_CATALOGUE_VARIABLE: "open_library"})
    assert isinstance(chosen, RecentCovers)
    assert isinstance(chosen.catalogue, OpenLibraryCatalogue)
    assert client is not None

    chosen, client = catalogue_from({BOOK_CATALOGUE_VARIABLE: "none"})
    assert isinstance(chosen, NoCatalogue)
    assert client is None


@pytest.mark.requirement("BOOK-006")
def test_the_core_server_process_reads_the_catalogue_from_its_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOGEAR_DATABASE_URL", "postgresql+psycopg://dogear@localhost/dogear")
    monkeypatch.setenv("DOGEAR_WORKER_URL", "http://localhost:8001")
    monkeypatch.delenv(BOOK_CATALOGUE_VARIABLE, raising=False)
    with pytest.raises(ConfigurationError):
        _ = production()

    monkeypatch.setenv(BOOK_CATALOGUE_VARIABLE, "none")
    assert production().wiring.catalogue is not None
