"""The reading intervals of a reading session over HTTP."""

from datetime import datetime
from uuid import UUID

import httpx
import pytest

from dogear_api import models

SESSION = f"/reading-sessions/{UUID(int=301)}"
TIMER = f"{SESSION}/timer"
START = "2026-03-14T16:00:00Z"
FIRST = {"startedAt": START, "stoppedAt": "2026-03-14T16:10:00Z"}
SECOND = {"startedAt": "2026-03-14T16:15:00Z", "stoppedAt": "2026-03-14T16:20:00Z"}
RUNNING = {"startedAt": "2026-03-14T16:15:00Z"}
LATER = "2026-03-14T16:25:00Z"


def body(*intervals: dict[str, str]) -> dict[str, object]:
    return {"intervals": list(intervals)}


async def started(client: httpx.AsyncClient) -> None:
    added = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    book = models.Book.model_validate_json(added.content).id
    response = await client.put(SESSION, json={"bookId": str(book), "startedAt": START})
    assert response.status_code == httpx.codes.OK


type Times = tuple[str, datetime | None, list[models.ReadingInterval] | None]


def times(response: httpx.Response) -> Times:
    """The state, the last stop and the reading intervals of an answer."""
    assert response.status_code == httpx.codes.OK
    found = models.ReadingSession.model_validate_json(response.content)
    return found.state, found.stoppedAt, found.intervals


def expected_times(state: str, stopped: str | None, *intervals: dict[str, str]) -> Times:
    return (
        state,
        None if stopped is None else datetime.fromisoformat(stopped),
        [models.ReadingInterval.model_validate(each, strict=False) for each in intervals] or None,
    )


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


def timer_minutes(response: httpx.Response) -> list[int | None]:
    found = models.BookmarkList.model_validate_json(response.content)
    return [each.timerMinutes for each in found.bookmarks]


def days_read(response: httpx.Response) -> list[tuple[str, int]]:
    assert response.status_code == httpx.codes.OK
    found = models.DayReadList.model_validate_json(response.content)
    return [(each.day.isoformat(), each.minutes) for each in found.days]


@pytest.mark.requirement("SES-017")
@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ((FIRST, SECOND), expected_times("awaiting_summary", SECOND["stoppedAt"], FIRST, SECOND)),
        ((FIRST, RUNNING), expected_times("reading", None, FIRST, RUNNING)),
        ((FIRST,), expected_times("awaiting_summary", FIRST["stoppedAt"])),
    ],
    ids=["two ended", "one running", "one"],
)
async def test_recorded_reading_intervals_are_answered_where_there_is_more_than_one(
    reader: httpx.AsyncClient, sent: tuple[dict[str, str], ...], expected: Times
) -> None:
    await started(reader)

    recorded = await reader.put(TIMER, json=body(*sent))
    read = await reader.get(SESSION)

    assert (times(recorded), times(read)) == (expected, expected)


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("sent", "status", "code"),
    [
        (body(SECOND), 422, "reading_intervals_out_of_order"),
        (body(), 422, "request_malformed"),
        ({"intervals": [{"startedAt": START, "stoppedAt": None}]}, 422, "request_malformed"),
    ],
    ids=["another start", "no interval", "a null stop"],
)
async def test_a_refused_list_of_reading_intervals_names_the_reason(
    reader: httpx.AsyncClient, sent: dict[str, object], status: int, code: str
) -> None:
    await started(reader)

    response = await reader.put(TIMER, json=sent)

    assert (response.status_code, problem(response)) == (status, code)


@pytest.mark.requirement("API-001")
async def test_reading_intervals_of_an_unknown_or_handed_in_session_are_refused(
    reader: httpx.AsyncClient,
) -> None:
    unknown = await reader.put(TIMER, json=body(FIRST))
    await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": FIRST["stoppedAt"]})
    _ = await reader.put(f"{SESSION}/completion", json={"completedAt": LATER})

    handed_in = await reader.put(TIMER, json=body(FIRST, SECOND))

    assert (unknown.status_code, problem(unknown)) == (404, "reading_session_unknown")
    assert (handed_in.status_code, problem(handed_in)) == (409, "reading_session_completed")


async def test_reading_intervals_without_a_sign_in_are_refused(
    client: httpx.AsyncClient,
) -> None:
    response = await client.put(TIMER, json=body(FIRST))

    assert response.status_code == httpx.codes.UNAUTHORIZED


@pytest.mark.requirement("SES-018")
@pytest.mark.parametrize(
    ("path", "hand_in"),
    [
        ("summary", {"text": "A fox outwits a crow.", "writtenAt": LATER}),
        ("completion", {"completedAt": LATER}),
    ],
)
async def test_a_hand_in_records_the_reading_intervals_that_it_holds(
    reader: httpx.AsyncClient, path: str, hand_in: dict[str, str]
) -> None:
    await started(reader)

    response = await reader.put(f"{SESSION}/{path}", json={**hand_in, **body(FIRST, SECOND)})

    assert times(response) == expected_times("completed", SECOND["stoppedAt"], FIRST, SECOND)


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("path", "hand_in"),
    [
        ("summary", {"text": "A fox outwits a crow.", "writtenAt": LATER}),
        ("completion", {"completedAt": LATER}),
    ],
)
async def test_a_hand_in_with_a_null_in_place_of_reading_intervals_is_malformed(
    reader: httpx.AsyncClient, path: str, hand_in: dict[str, str]
) -> None:
    await started(reader)

    response = await reader.put(f"{SESSION}/{path}", json={**hand_in, "intervals": None})

    assert (response.status_code, problem(response)) == (422, "request_malformed")


async def test_a_bookmark_holds_the_minutes_of_the_timer_where_the_reader_paused(
    reader: httpx.AsyncClient,
) -> None:
    await started(reader)
    _ = await reader.put(
        f"{SESSION}/completion", json={"completedAt": LATER, **body(FIRST, SECOND)}
    )

    response = await reader.get("/bookmarks")

    assert timer_minutes(response) == [15]


@pytest.mark.requirement("STAT-012", "SES-020")
async def test_a_reading_interval_that_ended_gives_a_day_read_before_the_hand_in(
    reader: httpx.AsyncClient,
) -> None:
    empty = await reader.get("/statistics/days")
    await started(reader)
    _ = await reader.put(TIMER, json=body(FIRST, SECOND))

    days = await reader.get("/statistics/days")
    over_time = await reader.get("/statistics")

    assert days_read(empty) == []
    assert days_read(days) == [("2026-03-14", 15)]
    assert over_time.json() == {"readingSessions": []}


async def test_minutes_beyond_the_bound_of_the_http_contract_are_answered_as_the_bound(
    reader: httpx.AsyncClient,
) -> None:
    await started(reader)
    ages = {"startedAt": START, "stoppedAt": "2500-03-14T16:00:00Z"}
    later = {"startedAt": "2500-03-14T16:10:00Z", "stoppedAt": "2500-03-14T16:20:00Z"}
    _ = await reader.put(
        f"{SESSION}/completion",
        json={"completedAt": "2500-03-14T16:25:00Z", **body(ages, later)},
    )

    bookmarks = await reader.get("/bookmarks")
    days = await reader.get("/statistics/days")

    assert timer_minutes(bookmarks) == [100_000_000]
    assert max(minutes for _, minutes in days_read(days)) == 100_000_000


async def test_the_days_read_without_a_sign_in_are_refused(client: httpx.AsyncClient) -> None:
    response = await client.get("/statistics/days")

    assert response.status_code == httpx.codes.UNAUTHORIZED
