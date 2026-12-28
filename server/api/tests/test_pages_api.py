import base64
import logging
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import ScriptedPageBreakChecker, ScriptedPageReader
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_application.ports import CheckedBreak, ReadPages
from dogear_domain.photo import PHOTO_MAX_BYTES
from dogear_domain.reading import Orientation, ReadPage
from dogear_logs.lines import JsonLines

SESSION = "/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e0f"
SCAN = SESSION + "/scans/018f4e9d-3c4d-7e5f-9a6b-7c8d9e0f1a2b"
PHOTO = b"\xff\xd8\xff-a-page"
ENCODED = base64.b64encode(PHOTO).decode()
TAKEN = "2026-03-14T16:21:00Z"
BODY = {"photo": ENCODED, "mediaType": "image/jpeg", "takenAt": TAKEN}
SENTENCE = "The owl counted the stars."
READ = ReadPages(
    pages=[
        ReadPage(number=12, text=SENTENCE, framing="whole", legibility="clear"),
        ReadPage(number=None, text="The end.", framing="clipped", legibility="poor"),
    ],
    model="model-p",
)
FINISHED = {"finishedAt": "2026-03-14T16:30:00Z"}


def problem(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, models.Problem.model_validate_json(response.content).code


async def started(client: httpx.AsyncClient) -> UUID:
    added = await client.post("/books", json={"title": "Three Owls", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    body = {"bookId": str(book), "startedAt": "2026-03-14T16:00:00Z"}
    assert (await client.put(SESSION, json=body)).status_code == httpx.codes.OK
    return book


async def stopped(client: httpx.AsyncClient) -> UUID:
    book = await started(client)
    stop = {"stoppedAt": "2026-03-14T16:20:00Z"}
    assert (await client.put(f"{SESSION}/stop", json=stop)).status_code == httpx.codes.OK
    return book


@pytest.mark.requirement("SCAN-001")
async def test_a_scan_answers_the_pages_and_the_session_names_the_progress(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    page_reader.answer = READ

    response = await reader.put(SCAN, json=BODY)
    session = await reader.get(SESSION)

    assert response.status_code == httpx.codes.OK
    assert response.json() == {"pages": [{"number": 12, "words": 5}, {"words": 2}]}
    assert (session.json()["wordsRead"], session.json()["lastPage"]) == (7, 12)
    assert session.json()["pagesRead"] == 2


@pytest.mark.requirement("SCAN-001")
@pytest.mark.parametrize("orientation", ["right", "bottom", "left"])
async def test_a_scan_names_the_orientation_of_a_page_that_does_not_stand_upright(
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    orientation: Orientation,
) -> None:
    _ = await stopped(reader)
    turned = ReadPage(
        number=12,
        text=SENTENCE,
        framing="whole",
        legibility="clear",
        orientation=orientation,
    )
    upright = ReadPage(number=13, text="The end.", framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[turned, upright], model="model-p")

    response = await reader.put(SCAN, json=BODY)

    assert response.json() == {
        "pages": [
            {"number": 12, "words": 5, "orientation": orientation},
            {"number": 13, "words": 2},
        ]
    }


@pytest.mark.requirement("SCAN-019")
@pytest.mark.requirement("SCAN-020")
async def test_a_session_names_the_photos_to_retake_until_they_are_taken_again(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    page_reader.answer = READ
    _ = await reader.put(SCAN, json=BODY)

    marked = await reader.get(SESSION)
    page = ReadPage(number=13, text="The end of it.", framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="model-p")
    first = SCAN.rpartition("/")[2]
    retake = {**BODY, "takenAt": "2026-03-14T16:22:00Z", "retakeOf": first}
    response = await reader.put(f"{SESSION}/scans/{UUID(int=9)}", json=retake)
    repaired = await reader.get(SESSION)

    assert marked.json()["photosToRetake"] == [{"scanId": first, "reason": "unreadable"}]
    assert response.status_code == httpx.codes.OK
    assert "photosToRetake" not in repaired.json()
    # The photo still gives its page 12.
    assert "photosNotUsed" not in repaired.json()
    assert repaired.json()["pagesRead"] == 2


@pytest.mark.requirement("SCAN-024")
async def test_a_session_names_the_photos_that_are_not_used(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    page = ReadPage(number=13, text="The end of it.", framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="model-p")
    _ = await reader.put(SCAN, json=BODY)
    again = {**BODY, "takenAt": "2026-03-14T16:22:00Z"}
    _ = await reader.put(f"{SESSION}/scans/{UUID(int=9)}", json=again)

    session = await reader.get(SESSION)

    assert session.json()["photosNotUsed"] == [SCAN.rpartition("/")[2]]


@pytest.mark.requirement("SCAN-045")
async def test_a_session_tells_what_each_photo_gives(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    before = await reader.get(SESSION)
    pages = [
        ReadPage(number=12, text=SENTENCE, framing="whole", legibility="clear"),
        ReadPage(number=13, text="The end.", framing="whole", legibility="poor"),
    ]
    page_reader.answer = ReadPages(pages=pages, model="model-p")
    _ = await reader.put(SCAN, json=BODY)
    first = SCAN.rpartition("/")[2]

    read = await reader.get(SESSION)
    page = ReadPage(number=13, text="The end of it.", framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="model-p")
    retake = {**BODY, "takenAt": "2026-03-14T16:22:00Z", "retakeOf": first}
    _ = await reader.put(f"{SESSION}/scans/{UUID(int=9)}", json=retake)
    repaired = await reader.get(SESSION)

    assert "photoPages" not in before.json()
    assert read.json()["photoPages"] == [
        {
            "scanId": first,
            "pages": [
                {"given": True, "number": 12},
                {"given": True, "number": 13, "reason": "unreadable"},
            ],
        }
    ]
    assert repaired.json()["photoPages"] == [
        {
            "scanId": first,
            "pages": [{"given": True, "number": 12}, {"given": False, "number": 13}],
        },
        {"scanId": str(UUID(int=9)), "pages": [{"given": True, "number": 13}]},
    ]


@pytest.mark.requirement("SCAN-045")
@pytest.mark.requirement("SCAN-017")
async def test_a_session_whose_timer_runs_after_a_pause_tells_what_its_photos_give(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    intervals = [
        {"startedAt": "2026-03-14T16:00:00Z", "stoppedAt": "2026-03-14T16:20:00Z"},
        {"startedAt": "2026-03-14T16:25:00Z"},
    ]
    resumed = await reader.put(f"{SESSION}/timer", json={"intervals": intervals})
    assert resumed.status_code == httpx.codes.OK
    pages = [
        ReadPage(number=12, text=SENTENCE, framing="whole", legibility="clear"),
        ReadPage(number=13, text="The end.", framing="whole", legibility="poor"),
    ]
    page_reader.answer = ReadPages(pages=pages, model="model-p")
    _ = await reader.put(SCAN, json=BODY)
    first = SCAN.rpartition("/")[2]

    session = await reader.get(SESSION)

    assert session.json()["state"] == "reading"
    assert session.json()["photoPages"] == [
        {
            "scanId": first,
            "pages": [
                {"given": True, "number": 12},
                {"given": True, "number": 13, "reason": "unreadable"},
            ],
        }
    ]
    assert session.json()["photosToRetake"] == [{"scanId": first, "reason": "unreadable"}]
    assert session.json()["wordsRead"] == 7
    assert session.json()["pagesRead"] == 2
    assert session.json()["lastPage"] == 13


@pytest.mark.requirement("SCAN-027")
async def test_a_session_names_the_missing_pages_until_they_are_photographed(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    later = {**BODY, "takenAt": "2026-03-14T16:22:00Z"}
    for scan, body, number in [(SCAN, BODY, 12), (f"{SESSION}/scans/{UUID(int=9)}", later, 14)]:
        page = ReadPage(number=number, text="The fox.", framing="whole", legibility="clear")
        page_reader.answer = ReadPages(pages=[page], model="model-p")
        _ = await reader.put(scan, json=body)

    with_gap = await reader.get(SESSION)
    page = ReadPage(number=13, text="The end of it.", framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="model-p")
    _ = await reader.put(f"{SESSION}/scans/{UUID(int=10)}", json=later)
    complete = await reader.get(SESSION)

    assert with_gap.json()["missingPages"] == [{"after": 12, "before": 14, "count": 1}]
    assert "missingPages" not in complete.json()


@pytest.mark.requirement("SCAN-036")
async def test_a_session_without_page_numbers_names_the_photos_around_a_missing_page(
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    page_break_checker: ScriptedPageBreakChecker,
) -> None:
    _ = await stopped(reader)
    page_break_checker.answers["The fox", "leaves."] = CheckedBreak("does_not", "m", "v")
    later = {**BODY, "takenAt": "2026-03-14T16:22:00Z"}
    after = f"{SESSION}/scans/{UUID(int=9)}"
    for scan, body, text in [(SCAN, BODY, "The fox"), (after, later, "leaves.")]:
        page = ReadPage(number=None, text=text, framing="whole", legibility="clear")
        page_reader.answer = ReadPages(pages=[page], model="model-p")
        _ = await reader.put(scan, json=body)

    session = await reader.get(SESSION)

    assert session.json()["missingBetweenPhotos"] == [
        {"afterScanId": SCAN.rpartition("/")[2], "beforeScanId": str(UUID(int=9))}
    ]
    assert "missingPages" not in session.json()


async def test_a_retake_of_something_that_is_no_identifier_is_refused(
    reader: httpx.AsyncClient,
) -> None:
    _ = await stopped(reader)

    response = await reader.put(SCAN, json={**BODY, "retakeOf": "the last one"})

    assert problem(response) == (422, "request_malformed")


async def test_a_session_without_pages_names_no_progress(reader: httpx.AsyncClient) -> None:
    _ = await stopped(reader)

    session = await reader.get(SESSION)

    assert "wordsRead" not in session.text
    assert "lastPage" not in session.text
    assert "pagesRead" not in session.text


async def test_a_finished_book_is_recorded_as_often_as_it_is_told(
    reader: httpx.AsyncClient,
) -> None:
    book = await stopped(reader)

    first = await reader.put(f"/books/{book}/finished", json=FINISHED)
    again = await reader.put(f"/books/{book}/finished", json=FINISHED)

    assert (first.status_code, again.status_code) == (204, 204)


async def test_an_unknown_book_is_not_finished(reader: httpx.AsyncClient) -> None:
    response = await reader.put(f"/books/{UUID(int=1)}/finished", json=FINISHED)

    assert problem(response) == (422, "book_unknown")


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({**BODY, "photo": "not base64 !!"}, "page_photo_malformed"),
        ({**BODY, "mediaType": "image/gif"}, "page_photo_malformed"),
        ({**BODY, "photo": ""}, "page_photo_malformed"),
    ],
)
async def test_a_photo_that_cannot_be_read_as_one_is_refused(
    reader: httpx.AsyncClient, body: dict[str, str], code: str
) -> None:
    _ = await stopped(reader)

    assert problem(await reader.put(SCAN, json=body)) == (422, code)


async def test_a_scan_body_over_the_cap_is_refused_before_it_is_parsed(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    large = base64.b64encode(PHOTO + bytes(PHOTO_MAX_BYTES * 2)).decode()

    response = await reader.put(SCAN, json={**BODY, "photo": large})

    assert problem(response) == (422, "page_photo_too_large")
    assert page_reader.read_in == []


@pytest.mark.requirement("SCAN-009")
@pytest.mark.parametrize(
    "taken", [None, "2026-03-14T16:21:00", "soon"], ids=["missing", "no time zone", "no moment"]
)
async def test_a_photo_without_the_moment_it_was_taken_is_refused(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader, taken: str | None
) -> None:
    _ = await stopped(reader)
    body = {"photo": ENCODED, "mediaType": "image/jpeg"}

    response = await reader.put(SCAN, json=body if taken is None else {**body, "takenAt": taken})

    assert problem(response) == (422, "request_malformed")
    assert page_reader.read_in == []


async def test_a_refusal_of_a_scan_has_its_status(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assert problem(await reader.put(SCAN, json=BODY)) == (404, "reading_session_unknown")
    _ = await started(reader)
    assert problem(await reader.put(SCAN, json=BODY)) == (409, "reading_session_not_stopped")
    stop = {"stoppedAt": "2026-03-14T16:20:00Z"}
    _ = await reader.put(f"{SESSION}/stop", json=stop)
    assert problem(await reader.put(SCAN, json=BODY)) == (503, "page_reading_unavailable")
    page_reader.answer = ReadPages(pages=[], model="model-p")
    assert problem(await reader.put(SCAN, json=BODY)) == (422, "page_not_recognised")


@pytest.mark.requirement("SCAN-010")
async def test_a_removed_photo_is_gone_from_the_session(
    reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    page_reader.answer = READ
    _ = await reader.put(SCAN, json=BODY)

    first = await reader.delete(SCAN)
    again = await reader.delete(SCAN)

    assert (first.status_code, again.status_code) == (204, 204)
    session = models.ReadingSession.model_validate_json((await reader.get(SESSION)).content)
    assert session.wordsRead is None


@pytest.mark.requirement("SES-004")
async def test_a_photo_of_an_unknown_session_is_not_removed(reader: httpx.AsyncClient) -> None:
    assert problem(await reader.delete(SCAN)) == (404, "reading_session_unknown")


@pytest.mark.requirement("SES-004")
async def test_another_account_scans_nothing_of_the_session(
    reader: httpx.AsyncClient, wiring: Wiring, page_reader: ScriptedPageReader
) -> None:
    _ = await stopped(reader)
    _ = await wiring.accounts.create("Anna", "reader", "open sesame")
    _ = await reader.post("/sign-in", json={"name": "Anna", "password": "open sesame"})

    response = await reader.put(SCAN, json=BODY)

    assert problem(response) == (404, "reading_session_unknown")
    assert page_reader.read_in == []


@pytest.mark.requirement("PRIV-003")
@pytest.mark.requirement("PRIV-005")
async def test_no_log_line_holds_the_photo_or_the_text_of_a_page(
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    _ = await stopped(reader)
    page_reader.answer = READ

    assert (await reader.put(SCAN, json=BODY)).status_code == httpx.codes.OK

    lines = [JsonLines().format(record) for record in caplog.records]
    assert lines
    assert not any(SENTENCE in line or ENCODED in line for line in lines)
