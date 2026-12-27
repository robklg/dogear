"""Challenges over the HTTP interface."""

from datetime import date, datetime, timedelta
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import FixedClock
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_derived.challenges import may_be_due
from dogear_domain.identifiers import AccountId

# The clock of the tests starts here.
FIRST_DAY = date(2026, 3, 14)


def of_day(response: httpx.Response) -> models.Challenge | None:
    assert response.status_code == httpx.codes.OK
    return models.ChallengeOfDay.model_validate_json(response.content).challenge


def code_of(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


def clock(wiring: Wiring) -> FixedClock:
    assert isinstance(wiring.clock, FixedClock)
    return wiring.clock


async def read(client: httpx.AsyncClient, on: date, minutes: int = 20) -> None:
    """A handed-in reading session in a book of its own."""
    book = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    identifier = models.Book.model_validate_json(book.content).id
    path = f"/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-{on.toordinal():012}"
    start = f"{on.isoformat()}T16:00:00Z"
    stop = f"{on.isoformat()}T16:{minutes:02}:00Z"
    body = {"bookId": str(identifier), "startedAt": start}
    for url, content in (
        (path, body),
        (f"{path}/stop", {"stoppedAt": stop}),
        (f"{path}/completion", {"completedAt": stop}),
        (f"{path}/assessment-request", {"language": "en"}),
    ):
        assert (await client.put(url, json=content)).is_success


async def account_of(client: httpx.AsyncClient) -> AccountId:
    response = await client.get("/account")
    return AccountId(models.Account.model_validate_json(response.content).id)


async def offered(wiring: Wiring, client: httpx.AsyncClient) -> tuple[models.Challenge, date]:
    """An offer of the weekly challenge on the first drawn day a week after a reading session."""
    await read(client, FIRST_DAY)
    account = await account_of(client)
    on = next(
        day
        for day in (FIRST_DAY + timedelta(days=number) for number in range(7, 30))
        if may_be_due(account, day, None, ())
    )
    clock(wiring).moment = datetime.fromisoformat(f"{on}T17:00:00+00:00")
    found = of_day(await client.post("/challenge", json={"day": on.isoformat()}))
    assert found is not None
    return found, on


def answer(choice: str, on: date) -> dict[str, str]:
    return {"choice": choice, "answeredAt": f"{on.isoformat()}T17:00:00+00:00"}


async def balance(client: httpx.AsyncClient) -> int:
    return models.Balance.model_validate_json((await client.get("/balance")).content).points


@pytest.mark.requirement("CHAL-010")
async def test_a_reader_without_reading_has_no_challenge(reader: httpx.AsyncClient) -> None:
    response = await reader.post("/challenge", json={"day": FIRST_DAY.isoformat()})

    assert response.content == b"{}"


@pytest.mark.requirement("CHAL-001", "CHAL-002", "CHAL-009", "SCORE-005")
async def test_a_challenge_is_offered_accepted_and_met(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    found, on = await offered(wiring, reader)
    assert (found.kind, found.state, found.points, found.target, found.usual) == (
        "weekly_reading_time",
        "offered",
        40,
        30,
        20,
    )
    assert (found.lastDay, found.progress, found.bookId) == (on + timedelta(days=6), None, None)
    assert found.questions is None
    path = f"/challenges/{found.id}/answer"

    accepted = of_day(await reader.put(path, json=answer("accepted", on)))
    before = await balance(reader)
    clock(wiring).moment = datetime.fromisoformat(f"{on}T18:00:00+00:00")
    # The acceptance was at 17:00, so a reading session of the next day counts.
    await read(reader, on + timedelta(days=1), minutes=30)
    met = of_day(
        await reader.post("/challenge", json={"day": (on + timedelta(days=1)).isoformat()})
    )

    assert accepted is not None
    assert accepted.state == "accepted"
    assert met is not None
    assert (met.state, met.progress) == ("met", 30)
    assert await balance(reader) == before + 60 + 40


@pytest.mark.requirement("CHAL-002", "CHAL-012")
async def test_a_challenge_refuses_with_its_codes(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    found, on = await offered(wiring, reader)
    path = f"/challenges/{found.id}/answer"
    unknown = f"/challenges/{UUID(int=9)}/answer"

    none = await reader.put(unknown, json=answer("accepted", on))
    question = await reader.put(f"/challenges/{found.id}/answers/{UUID(int=9)}", json={"option": 0})
    skipped = of_day(await reader.put(path, json=answer("skipped", on)))
    again = await reader.put(path, json=answer("accepted", on))

    assert (none.status_code, code_of(none)) == (404, "challenge_unknown")
    assert (question.status_code, code_of(question)) == (404, "question_unknown")
    assert skipped is None
    assert (again.status_code, code_of(again)) == (409, "challenge_answered")


@pytest.mark.requirement("CHAL-002")
async def test_a_replaced_challenge_is_refused(wiring: Wiring, reader: httpx.AsyncClient) -> None:
    found, on = await offered(wiring, reader)
    account = await account_of(reader)
    later = next(
        day
        for day in (on + timedelta(days=number) for number in range(7, 30))
        if may_be_due(account, day, None, ())
    )
    clock(wiring).moment = datetime.fromisoformat(f"{later}T17:00:00+00:00")
    newer = of_day(await reader.post("/challenge", json={"day": later.isoformat()}))

    response = await reader.put(f"/challenges/{found.id}/answer", json=answer("accepted", later))

    assert newer is not None
    assert newer.id != found.id
    assert (response.status_code, code_of(response)) == (409, "challenge_replaced")
