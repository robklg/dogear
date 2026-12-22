import asyncio
import logging
import logging.config
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import timedelta
from typing import override
from urllib.parse import quote

import httpx
import pytest

from dogear_adapters.google_books import TIME_LIMIT, GoogleBooksCatalogue, new_client
from dogear_application.ports import Candidate, CandidatePage
from dogear_domain.books import Cover, Search, SearchText
from dogear_domain.language import Language
from dogear_domain.rejection import Rejected
from dogear_logs.setup import CONFIGURATION

KEY = "the-instance-key"
JPEG = b"\xff\xd8\xff\xe0 a picture of a fox"
THUMBNAIL = (
    "http://books.google.com/books/content?id=zyTCAlFPjgYC&printsec=frontcover&img=1&zoom=1"
    "&edge=curl&source=gbs_api"
)
VOLUME: dict[str, object] = {
    "id": "zyTCAlFPjgYC",
    "volumeInfo": {
        "title": "De Ilias",
        "authors": ["Homerus", "Carel Vosmaer"],
        "language": "nl",
        "pageCount": 480,
        "imageLinks": {"thumbnail": THUMBNAIL},
    },
}
DE_ILIAS = Candidate(
    title="De Ilias",
    author="Homerus, Carel Vosmaer",
    authors=("Homerus", "Carel Vosmaer"),
    language=Language("nl"),
    page_count=480,
    cover_id="gb-zyTCAlFPjgYC",
)
HANDLED = Callable[[httpx.Request], httpx.Response]
LIMIT = timedelta(seconds=5)


def catalogue(
    handler: HANDLED, limit: timedelta = LIMIT
) -> tuple[GoogleBooksCatalogue, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    client = new_client(httpx.MockTransport(record))
    return GoogleBooksCatalogue(client, key=KEY, time_limit=limit), requests


def volumes(*items: object, total: int | None = None) -> HANDLED:
    body: dict[str, object] = {
        "kind": "books#volumes",
        "totalItems": len(items) if total is None else total,
    }
    if items:
        body["items"] = list(items)
    return lambda _: httpx.Response(200, json=body)


def search_of(
    text: str, language: str | None = None, author: str | None = None, page: int = 1
) -> Search:
    return Search(SearchText(text), None if language is None else Language(language), author, page)


@pytest.mark.requirement("BOOK-003")
async def test_a_volume_becomes_a_candidate() -> None:
    found, requests = catalogue(volumes(VOLUME))

    assert await found.search(search_of("ilias")) == CandidatePage([DE_ILIAS], more=False)
    (request,) = requests
    assert (request.url.scheme, request.url.host, request.url.path) == (
        "https",
        "www.googleapis.com",
        "/books/v1/volumes",
    )
    params = request.url.params
    assert params["q"] == "ilias"
    assert params["maxResults"] == "5"
    assert params["startIndex"] == "0"
    assert params["key"] == KEY


@pytest.mark.requirement("BOOK-003")
async def test_a_volume_with_only_a_title_is_a_candidate() -> None:
    found, _ = catalogue(volumes({"volumeInfo": {"title": " Owls "}}))

    page = await found.search(search_of("owls"))

    assert page == CandidatePage([Candidate(title="Owls")], more=False)


@pytest.mark.requirement("BOOK-003")
@pytest.mark.parametrize(
    "info",
    [
        {"title": "  "},
        {"authors": ["Nobody"]},
        {"title": "T", "pageCount": 0, "language": "xx"},
    ],
)
async def test_a_volume_without_a_title_is_left_out_and_an_unusable_property_is_missing(
    info: dict[str, object],
) -> None:
    found, _ = catalogue(volumes({"volumeInfo": info}))

    page = await found.search(search_of("owls"))

    assert isinstance(page, CandidatePage)
    assert [candidate.title for candidate in page.candidates] in ([], ["T"])
    for candidate in page.candidates:
        assert (candidate.language, candidate.page_count) == (None, None)


@pytest.mark.requirement("BOOK-003")
async def test_an_isbn_is_searched_as_an_isbn() -> None:
    found, requests = catalogue(volumes())

    _ = await found.search(search_of("978-0-306-40615-7"))

    assert requests[0].url.params["q"] == "isbn:9780306406157"


@pytest.mark.requirement("BOOK-008")
@pytest.mark.requirement("BOOK-009")
async def test_the_language_the_author_and_the_page_are_asked_for() -> None:
    found, requests = catalogue(volumes(VOLUME, total=12))

    page = await found.search(search_of("ilias", "nl", "Homerus", 2))

    assert isinstance(page, CandidatePage)
    assert page.more
    params = requests[0].url.params
    assert params["langRestrict"] == "nl"
    assert params["q"] == 'ilias inauthor:"Homerus"'
    assert params["startIndex"] == "5"


@pytest.mark.requirement("BOOK-003")
async def test_a_text_cannot_add_a_field_of_the_query_language() -> None:
    found, requests = catalogue(volumes())

    _ = await found.search(search_of('x inauthor:"y" intitle:z', author='a"b'))

    assert requests[0].url.params["q"] == 'x inauthor y intitle z inauthor:"a b"'


@pytest.mark.requirement("BOOK-003")
async def test_a_search_without_a_word_asks_nothing() -> None:
    found, requests = catalogue(volumes())

    assert await found.search(search_of("::")) == CandidatePage([], more=False)
    assert requests == []


@pytest.mark.requirement("BOOK-003")
async def test_there_is_a_next_page_while_the_total_exceeds_the_pages_so_far() -> None:
    found, _ = catalogue(volumes(VOLUME, total=6))

    first = await found.search(search_of("ilias"))
    last = await found.search(search_of("ilias", page=2))

    assert isinstance(first, CandidatePage)
    assert first.more
    assert isinstance(last, CandidatePage)
    assert not last.more


@pytest.mark.requirement("PRIV-004")
async def test_a_request_holds_the_search_and_the_key_and_nothing_else() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "books.google.com":
            return httpx.Response(200, content=JPEG)
        return volumes(VOLUME)(request)

    found, requests = catalogue(answer)

    _ = await found.search(search_of("ilias", "nl", "Homerus"))
    _ = await found.cover("gb-zyTCAlFPjgYC")

    assert len(requests) == 2
    for request in requests:
        assert "dogear" not in str(request.headers).lower()
        assert "dogear" not in str(request.url).lower()
        assert request.url.host in {"www.googleapis.com", "books.google.com"}
        assert request.content == b""
    assert set(requests[0].url.params) == {
        "q",
        "langRestrict",
        "startIndex",
        "maxResults",
        "key",
    }
    assert "key" not in requests[1].url.params


@pytest.mark.requirement("PRIV-004")
async def test_a_cover_id_holds_no_address_of_the_catalogue() -> None:
    found, _ = catalogue(volumes(VOLUME))

    page = await found.search(search_of("ilias"))

    assert isinstance(page, CandidatePage)
    (candidate,) = page.candidates
    assert candidate.cover_id == "gb-zyTCAlFPjgYC"


@pytest.mark.requirement("PRIV-004")
@pytest.mark.parametrize(
    "thumbnail",
    [
        "https://evil.example/books/content?id=zyTCAlFPjgYC",
        "https://books.google.com.evil.example/books/content?id=zyTCAlFPjgYC",
        "https://books.google.com/books/content?id=a/../b",
        "https://books.google.com/books/content",
    ],
)
async def test_a_thumbnail_outside_the_allowed_hosts_or_without_a_plain_id_gives_no_cover(
    thumbnail: str,
) -> None:
    volume = {"volumeInfo": {"title": "T", "imageLinks": {"thumbnail": thumbnail}}}
    found, _ = catalogue(volumes(volume))

    assert await found.search(search_of("t")) == CandidatePage([Candidate(title="T")], more=False)


@pytest.mark.requirement("BOOK-004")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(429),
        httpx.Response(500),
        httpx.Response(403),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"items": "none"}),
    ],
)
async def test_a_refusal_or_an_unreadable_answer_is_an_outage(response: httpx.Response) -> None:
    found, _ = catalogue(lambda _: response)

    assert await found.search(search_of("ilias")) == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-004")
async def test_a_failure_to_connect_is_an_outage() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    found, _ = catalogue(refuse)

    assert await found.search(search_of("ilias")) == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-004")
async def test_a_search_that_takes_too_long_is_an_outage() -> None:
    class Slow(httpx.AsyncBaseTransport):
        @override
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(1)
            return httpx.Response(200, json={})

    found = GoogleBooksCatalogue(new_client(Slow()), key=KEY, time_limit=timedelta(milliseconds=50))

    assert await found.search(search_of("ilias")) == Rejected("book_catalogue_unavailable")


def test_the_time_limit_of_a_question_is_ten_seconds() -> None:
    assert timedelta(seconds=10) == TIME_LIMIT


TEXT = "zebra quokka & 100% fjord"


@contextmanager
def lines_as_the_server_writes_them() -> Generator[None]:
    root = logging.getLogger()
    level, handlers = root.level, root.handlers[:]
    logging.config.dictConfig(CONFIGURATION)
    try:
        yield
    finally:
        root.setLevel(level)
        root.handlers[:] = handlers


@pytest.mark.requirement("PRIV-004")
@pytest.mark.parametrize("outcome", ["answer", "outage", "unreadable", "unreachable"])
async def test_no_log_line_holds_the_key_or_the_search_text(
    outcome: str, capsys: pytest.CaptureFixture[str]
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if outcome == "unreachable":
            raise httpx.ConnectError(f"no route to {request.url}", request=request)
        if outcome == "outage":
            return httpx.Response(429)
        if outcome == "unreadable":
            return httpx.Response(200, text="not json")
        return volumes(VOLUME)(request)

    found, _ = catalogue(answer)
    with lines_as_the_server_writes_them():
        _ = await found.search(search_of(TEXT))

    written = capsys.readouterr().out
    for line in written.splitlines():
        for form in (KEY, TEXT, quote(TEXT), TEXT.replace(" ", "+"), "zebra", "quokka"):
            assert form not in line
    if outcome != "answer":
        assert "book_catalogue_gave_no_answer" in written


@pytest.mark.requirement("BOOK-005")
async def test_a_cover_is_fetched_by_its_identifier_through_a_redirect() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host == "books.google.com":
            return httpx.Response(
                302, headers={"location": "https://books.googleusercontent.com/x/fox.jpg"}
            )
        return httpx.Response(200, content=JPEG)

    found, requests = catalogue(answer)

    assert await found.cover("gb-zyTCAlFPjgYC") == Cover(JPEG)
    assert requests[0].url.host == "books.google.com"
    assert requests[0].url.params["id"] == "zyTCAlFPjgYC"
    assert [request.url.host for request in requests] == [
        "books.google.com",
        "books.googleusercontent.com",
    ]


@pytest.mark.requirement("BOOK-005")
async def test_a_redirect_to_another_host_is_an_outage() -> None:
    found, requests = catalogue(
        lambda _: httpx.Response(302, headers={"location": "https://evil.example/x.jpg"})
    )

    assert await found.cover("gb-zyTCAlFPjgYC") == Rejected("book_catalogue_unavailable")
    assert len(requests) == 1


@pytest.mark.requirement("BOOK-005")
@pytest.mark.parametrize(
    "cover_id", ["22", "gb-", "gb-a/b", "gb-a?b=c", "gb-" + "a" * 33, "gb-é", "GB-abc", ""]
)
async def test_an_identifier_that_the_catalogue_did_not_give_is_unknown(cover_id: str) -> None:
    found, requests = catalogue(volumes())

    assert await found.cover(cover_id) == Rejected("book_cover_unknown")
    assert requests == []


@pytest.mark.requirement("BOOK-005")
async def test_an_unknown_cover_is_unknown_and_a_fault_is_an_outage() -> None:
    assert await catalogue(lambda _: httpx.Response(404))[0].cover("gb-abc") == Rejected(
        "book_cover_unknown"
    )
    assert await catalogue(lambda _: httpx.Response(500))[0].cover("gb-abc") == Rejected(
        "book_catalogue_unavailable"
    )
    assert await catalogue(lambda _: httpx.Response(200, content=b"not a jpeg"))[0].cover(
        "gb-abc"
    ) == Rejected("book_catalogue_unavailable")


@pytest.mark.requirement("BOOK-015")
@pytest.mark.parametrize(
    ("fields", "publisher", "year"),
    [
        ({"publisher": " Athenaeum ", "publishedDate": "2012-05"}, "Athenaeum", 2012),
        ({"publisher": "Athenaeum"}, "Athenaeum", None),
        ({"publishedDate": "2012"}, None, 2012),
        ({"publisher": "", "publishedDate": "unknown"}, None, None),
        ({}, None, None),
    ],
)
async def test_a_volume_names_its_publisher_and_year_where_known(
    fields: dict[str, object], publisher: str | None, year: int | None
) -> None:
    found, _ = catalogue(volumes({"volumeInfo": {"title": "T", **fields}}))

    page = await found.search(search_of("t"))

    assert isinstance(page, CandidatePage)
    (candidate,) = page.candidates
    assert (candidate.publisher, candidate.year) == (publisher, year)
