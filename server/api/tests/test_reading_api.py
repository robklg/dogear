import base64
from dataclasses import replace
from datetime import date, datetime
from uuid import UUID

import httpx
import pytest

from dogear_adapters.fakes import MemoryDatabase, ScriptedPageReader
from dogear_api import models
from dogear_api.composition import Wiring
from dogear_application.ports import ReadPages
from dogear_domain.reading import ReadPage

SESSION = "/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e0f"
SCAN = SESSION + "/scans/018f4e9d-3c4d-7e5f-9a6b-7c8d9e0f1a2b"
PHOTO = base64.b64encode(b"\xff\xd8\xff-a-page").decode()
PAGE = "The fox saw a crow with a piece of cheese."
# Words enough for a timer of 20 minutes to be the reading time.
LONG_PAGE = f"{PAGE} {'Then it waited on. ' * 300}"
START = "2026-03-14T16:00:00Z"
STOP = "2026-03-14T16:20:00Z"
WRITTEN = "2026-03-14T16:25:00Z"
SUMMARY = {"text": "A fox outwits a crow.", "writtenAt": WRITTEN}


def earned(**points: int) -> models.EarnedScore:
    """What a reading session earned, as the points of each part."""
    parts = [models.ScorePart(key=key, points=each) for key, each in points.items()]
    return models.EarnedScore(points=sum(points.values()), parts=parts)


def problem(response: httpx.Response) -> str:
    return models.Problem.model_validate_json(response.content).code


def session(response: httpx.Response) -> models.ReadingSession:
    assert response.status_code == httpx.codes.OK
    return models.ReadingSession.model_validate_json(response.content)


async def added_book(client: httpx.AsyncClient) -> UUID:
    response = await client.post("/books", json={"title": "The Fox and the Crow", "language": "en"})
    assert response.status_code == httpx.codes.CREATED
    return models.Book.model_validate_json(response.content).id


async def started(client: httpx.AsyncClient) -> models.ReadingSession:
    book = await added_book(client)
    return session(await client.put(SESSION, json={"bookId": str(book), "startedAt": START}))


async def test_an_added_book_is_listed(reader: httpx.AsyncClient) -> None:
    body = {"title": " The Fox and the Crow ", "language": "en", "pageCount": 48}

    added = await reader.post("/books", json=body)
    listed = await reader.get("/books")

    book = models.Book.model_validate_json(added.content)
    assert added.status_code == httpx.codes.CREATED
    assert (book.title, book.language, book.pageCount) == ("The Fox and the Crow", "en", 48)
    assert models.BookList.model_validate_json(listed.content).books == [book]


async def test_a_book_without_a_page_count_leaves_the_field_out(reader: httpx.AsyncClient) -> None:
    response = await reader.post("/books", json={"title": "De vos en de raaf", "language": "nl"})

    assert "pageCount" not in response.text


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"title": "  ", "language": "en"}, "book_title_blank"),
        ({"title": "The Fox and the Crow", "language": "english"}, "language_malformed"),
        ({"title": "The Fox and the Crow", "language": "dut"}, "language_malformed"),
        (
            {"title": "The Fox and the Crow", "language": "en", "pageCount": 0},
            "book_page_count_out_of_range",
        ),
        ({"title": "The Fox and the Crow"}, "request_malformed"),
        (
            {"title": "The Fox and the Crow", "language": "en", "pageCount": None},
            "request_malformed",
        ),
    ],
)
async def test_a_refused_book_names_the_reason_as_a_code(
    reader: httpx.AsyncClient, body: dict[str, str | int | None], code: str
) -> None:
    response = await reader.post("/books", json=body)

    assert response.status_code == httpx.codes.UNPROCESSABLE_ENTITY
    assert problem(response) == code


async def assessed_session(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> models.ReadingSession:
    """A handed-in reading session with a photographed page and its questions."""
    page = ReadPage(number=12, text=LONG_PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    photo = {"photo": PHOTO, "mediaType": "image/jpeg", "takenAt": STOP}
    assert (await reader.put(SCAN, json=photo)).status_code == httpx.codes.OK
    _ = await reader.put(f"{SESSION}/summary", json=SUMMARY)
    requested = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})
    assert requested.status_code == httpx.codes.NO_CONTENT
    assert await wiring.assessment.assess_next()
    return session(await reader.get(SESSION))


async def test_a_reader_records_a_reading_session_from_start_to_score(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_session(wiring, reader, page_reader)
    assert assessed.questions is not None
    answered = assessed
    for question in assessed.questions:
        body = {"option": question.rightOption}
        answered = session(await reader.put(f"{SESSION}/answers/{question.id}", json=body))

    assert (assessed.state, assessed.questionsAwaited) == ("completed", False)
    assert assessed.score == models.Score(unit="points", amount=55)
    assert assessed.earned == earned(reading=40, summary=15)
    assert [question.chosenOption for question in assessed.questions] == [None, None, None]
    assert [question.page for question in assessed.questions] == [12, 12, 12]
    assert answered.score == models.Score(unit="points", amount=58, understanding=100)
    assert answered.earned == earned(reading=40, summary=15, right_answers=3)


@pytest.mark.requirement("SCORE-002")
async def test_each_right_answer_is_earned_as_it_is_given(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_session(wiring, reader, page_reader)
    assert assessed.questions is not None

    found: list[models.EarnedScore | None] = []
    for question in assessed.questions:
        body = {"option": question.rightOption}
        answered = session(await reader.put(f"{SESSION}/answers/{question.id}", json=body))
        found.append(answered.earned)

    assert found == [earned(reading=40, summary=15, right_answers=right) for right in (1, 2, 3)]


@pytest.mark.requirement("SCORE-002")
async def test_the_reading_is_told_once_the_pages_are_complete(
    reader: httpx.AsyncClient,
) -> None:
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})

    handed_in = session(await reader.put(f"{SESSION}/summary", json=SUMMARY))
    requested = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})

    # While photos can still come, the reading is not told yet.
    assert handed_in.earned == earned(summary=15)
    assert requested.status_code == httpx.codes.NO_CONTENT
    assert session(await reader.get(SESSION)).earned == earned(reading=40, summary=15)


@pytest.mark.requirement("SCORE-005")
async def test_a_reader_asks_for_their_balance(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    before = await reader.get("/balance")

    _ = await assessed_session(wiring, reader, page_reader)
    after = await reader.get("/balance")

    assert (before.status_code, before.json()) == (200, {"points": 0})
    streak = {"days": 1, "lastDay": "2026-03-14"}
    assert (after.status_code, after.json()) == (200, {"points": 55, "streak": streak})


async def read_twenty_minutes(client: httpx.AsyncClient, book: UUID, day: int) -> str:
    """A handed-in reading session of this day of March 2026, with its time told. Its path."""
    path = f"/reading-sessions/018f4e9b-1a2b-7c3d-9e4f-5a6b7c8d9e{day:02}"
    start = f"2026-03-{day}T16:00:00Z"
    stop = f"2026-03-{day}T16:20:00Z"
    _ = await client.put(path, json={"bookId": str(book), "startedAt": start})
    _ = await client.put(f"{path}/stop", json={"stoppedAt": stop})
    _ = await client.put(f"{path}/summary", json={"text": SUMMARY["text"], "writtenAt": stop})
    requested = await client.put(f"{path}/assessment-request", json={"language": "en"})
    assert requested.status_code == httpx.codes.NO_CONTENT
    return path


@pytest.mark.requirement("STREAK-001")
async def test_the_balance_holds_the_streak_once_a_day_counts(reader: httpx.AsyncClient) -> None:
    book = await added_book(reader)
    before = models.Balance.model_validate_json((await reader.get("/balance")).content)

    _ = await read_twenty_minutes(reader, book, 13)
    _ = await read_twenty_minutes(reader, book, 14)
    after = models.Balance.model_validate_json((await reader.get("/balance")).content)

    assert before.streak is None
    assert after.streak == models.Streak(days=2, lastDay=date(2026, 3, 14))


@pytest.mark.requirement("SCORE-007")
async def test_the_second_day_of_a_streak_shows_its_part(reader: httpx.AsyncClient) -> None:
    book = await added_book(reader)
    _ = await read_twenty_minutes(reader, book, 13)

    path = await read_twenty_minutes(reader, book, 14)

    expected = earned(reading=40, streak=5, summary=15)
    assert session(await reader.get(path)).earned == expected
    bookmarks = models.BookmarkList.model_validate_json((await reader.get("/bookmarks")).content)
    assert [each.earned for each in bookmarks.bookmarks] == [expected]


@pytest.mark.requirement("SCORE-005")
async def test_a_parent_asks_for_the_balance_of_their_own_reading(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await assessed_session(wiring, reader, page_reader)
    _ = await wiring.accounts.create("Owl", "parent", "open sesame")
    _ = await reader.post("/sign-in", json={"name": "Owl", "password": "open sesame"})

    response = await reader.get("/balance")

    assert (response.status_code, response.json()) == (200, {"points": 0})


@pytest.mark.requirement("SES-015")
async def test_the_start_is_stored_as_the_same_moment_and_gives_the_day(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    book = await added_book(reader)
    body = {"bookId": str(book), "startedAt": "2026-03-15T01:00:00+09:00"}

    answered = session(await reader.put(SESSION, json=body))

    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    (stored,) = database.state.sessions.values()
    assert answered.startedAt == datetime.fromisoformat(START)
    assert stored.day == date(2026, 3, 15)


@pytest.mark.requirement("SCORE-006")
async def test_a_reading_session_without_a_day_earns_nothing_and_has_the_earlier_score(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await assessed_session(wiring, reader, page_reader)
    database = wiring.database
    assert isinstance(database, MemoryDatabase)
    ((identifier, stored),) = database.state.sessions.items()
    database.state.sessions[identifier] = replace(stored, day=None)

    found = session(await reader.get(SESSION))
    listed = models.BookmarkList.model_validate_json((await reader.get("/bookmarks")).content)
    balance = await reader.get("/balance")

    (bookmark,) = listed.bookmarks
    assert "earned" not in found.model_fields_set
    assert "earned" not in bookmark.model_fields_set
    assert found.score == bookmark.score == models.Score(unit="points", amount=1)
    assert balance.json() == {"points": 0}


async def assessed_with_goals(
    wiring: Wiring,
    reader: httpx.AsyncClient,
    page_reader: ScriptedPageReader,
    goals: list[str],
) -> models.ReadingSession:
    """As `assessed_session`, for a reading session that started with these goals."""
    page = ReadPage(number=12, text=LONG_PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    book = await added_book(reader)
    start = {"bookId": str(book), "startedAt": START, "goals": goals}
    _ = await reader.put(SESSION, json=start)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    photo = {"photo": PHOTO, "mediaType": "image/jpeg", "takenAt": STOP}
    _ = await reader.put(SCAN, json=photo)
    _ = await reader.put(f"{SESSION}/summary", json=SUMMARY)
    _ = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})
    assert await wiring.assessment.assess_next()
    return session(await reader.get(SESSION))


@pytest.mark.requirement("QUIZ-005")
async def test_without_the_goal_there_are_three_questions_and_no_inferential_one(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_with_goals(wiring, reader, page_reader, ["vocabulary"])

    assert assessed.questions is not None
    assert len(assessed.questions) == 3
    assert "inferentialQuestions" not in assessed.model_fields_set


@pytest.mark.requirement("QUIZ-005")
@pytest.mark.requirement("QUIZ-006")
async def test_findings_are_told_after_the_last_answer_of_both_kinds(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_with_goals(wiring, reader, page_reader, ["comprehension"])
    assert assessed.questions is not None
    assert assessed.inferentialQuestions is not None

    answers = [assessed]
    for question in [*assessed.questions, *assessed.inferentialQuestions]:
        body = {"option": question.rightOption}
        answers.append(session(await reader.put(f"{SESSION}/answers/{question.id}", json=body)))

    assert (len(assessed.questions), len(assessed.inferentialQuestions)) == (3, 2)
    assert [each.summaryFindings for each in answers[:-1]] == [None] * 5
    last = answers[-1]
    assert last.summaryFindings == 3 * [
        models.SummaryFinding(
            kind="missing", text="What was left out.", quote="The fox saw a", page=12
        )
    ]
    assert last.inferentialQuestions is not None
    assert [each.chosenOption is not None for each in last.inferentialQuestions] == [True, True]


async def test_a_score_is_listed_with_the_bookmark(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    _ = await assessed_session(wiring, reader, page_reader)

    listed = models.BookmarkList.model_validate_json((await reader.get("/bookmarks")).content)

    (bookmark,) = listed.bookmarks
    assert bookmark.score == models.Score(unit="points", amount=55)
    assert bookmark.earned == earned(reading=40, summary=15)
    assert bookmark.openQuestions


@pytest.mark.requirement("SES-010")
async def test_a_reader_states_how_long_they_read(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_session(wiring, reader, page_reader)

    stated = session(await reader.put(f"{SESSION}/reading-time", json={"minutes": 10}))
    listed = models.BookmarkList.model_validate_json((await reader.get("/bookmarks")).content)

    assert assessed.readingTime == models.ReadingTime(minutes=20, asked=False)
    assert stated.readingTime == models.ReadingTime(minutes=10, asked=False)
    assert stated.score == models.Score(unit="points", amount=35)
    assert stated.earned == earned(reading=20, summary=15)
    assert listed.bookmarks[0].readingTime == stated.readingTime


@pytest.mark.requirement("API-001")
@pytest.mark.requirement("SES-010")
async def test_a_refused_reading_time_names_the_reason_as_a_code(
    reader: httpx.AsyncClient,
) -> None:
    _ = await started(reader)
    path = f"{SESSION}/reading-time"
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})

    unfinished = await reader.put(path, json={"minutes": 10})
    _ = await reader.put(f"{SESSION}/completion", json={"completedAt": WRITTEN})
    long = await reader.put(path, json={"minutes": 21})
    none = await reader.put(path, json={"minutes": 0})

    assert (unfinished.status_code, problem(unfinished)) == (
        httpx.codes.CONFLICT,
        "reading_session_not_completed",
    )
    assert (long.status_code, problem(long)) == (
        httpx.codes.UNPROCESSABLE_ENTITY,
        "reading_time_too_long",
    )
    assert problem(none) == "request_malformed"


@pytest.mark.requirement("API-001")
@pytest.mark.requirement("QUIZ-002")
async def test_a_refused_answer_names_the_reason_as_a_code(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    assessed = await assessed_session(wiring, reader, page_reader)
    assert assessed.questions is not None
    question = assessed.questions[0]
    path = f"{SESSION}/answers/{question.id}"
    _ = await reader.put(path, json={"option": question.rightOption})

    other = await reader.put(path, json={"option": (question.rightOption + 1) % 3})
    unknown = await reader.put(f"{SESSION}/answers/{UUID(int=999)}", json={"option": 0})
    outside = await reader.put(path, json={"option": 3})

    assert (other.status_code, problem(other)) == (httpx.codes.CONFLICT, "question_answered")
    assert (unknown.status_code, problem(unknown)) == (httpx.codes.NOT_FOUND, "question_unknown")
    assert problem(outside) == "request_malformed"


@pytest.mark.requirement("API-001")
async def test_the_pages_of_an_unfinished_reading_session_are_not_complete(
    reader: httpx.AsyncClient,
) -> None:
    _ = await started(reader)

    response = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})

    assert (response.status_code, problem(response)) == (
        httpx.codes.CONFLICT,
        "reading_session_not_completed",
    )


async def test_a_parent_records_a_reading_session_too(
    wiring: Wiring, client: httpx.AsyncClient
) -> None:
    _ = await wiring.accounts.create("Elder", "parent", "open sesame")
    _ = await client.post("/sign-in", json={"name": "Elder", "password": "open sesame"})

    reading = await started(client)

    assert reading.state == "reading"


@pytest.mark.requirement("SES-006")
async def test_the_unfinished_reading_sessions_are_listed(reader: httpx.AsyncClient) -> None:
    async def listed() -> list[models.ReadingSession]:
        response = await reader.get("/reading-sessions")
        assert response.status_code == httpx.codes.OK
        return models.ReadingSessionList.model_validate_json(response.content).readingSessions

    before = await listed()
    reading = await started(reader)
    while_reading = await listed()
    awaiting = session(await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP}))
    stopped = await listed()
    _ = await reader.put(f"{SESSION}/summary", json=SUMMARY)

    assert (before, while_reading, stopped) == ([], [reading], [awaiting])
    assert await listed() == []


@pytest.mark.requirement("SES-007")
async def test_a_reading_session_is_discarded_until_it_has_a_summary(
    reader: httpx.AsyncClient,
) -> None:
    reading = await started(reader)
    start = {"bookId": str(reading.bookId), "startedAt": START}

    discarded = [await reader.delete(SESSION), await reader.delete(SESSION)]
    gone = await reader.get(SESSION)
    again = await reader.put(SESSION, json=start)

    assert [response.status_code for response in discarded] == [httpx.codes.NO_CONTENT] * 2
    assert (gone.status_code, problem(gone)) == (404, "reading_session_unknown")
    assert (again.status_code, problem(again)) == (409, "reading_session_discarded")


@pytest.mark.requirement("SES-007")
async def test_a_completed_reading_session_is_not_discarded(reader: httpx.AsyncClient) -> None:
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    completed = session(await reader.put(f"{SESSION}/summary", json=SUMMARY))

    refused = await reader.delete(SESSION)

    assert (refused.status_code, problem(refused)) == (409, "reading_session_completed")
    assert session(await reader.get(SESSION)) == completed


@pytest.mark.requirement("SES-003")
async def test_every_repeated_request_returns_the_recorded_reading_session(
    reader: httpx.AsyncClient,
) -> None:
    reading = await started(reader)
    start = {"bookId": str(reading.bookId), "startedAt": START}

    again = session(await reader.put(SESSION, json=start))
    awaiting = session(await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP}))
    awaiting_again = session(await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP}))
    completed = session(await reader.put(f"{SESSION}/summary", json=SUMMARY))
    completed_again = session(await reader.put(f"{SESSION}/summary", json=SUMMARY))

    assert (again, awaiting_again, completed_again) == (reading, awaiting, completed)


@pytest.mark.requirement("API-001")
async def test_a_refused_transition_names_the_reason_as_a_code(reader: httpx.AsyncClient) -> None:
    reading = await started(reader)
    later = {"bookId": str(reading.bookId), "startedAt": STOP}

    conflict = await reader.put(SESSION, json=later)
    too_early = await reader.put(f"{SESSION}/summary", json=SUMMARY)
    backwards = await reader.put(f"{SESSION}/stop", json={"stoppedAt": "2026-03-14T15:00:00Z"})
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    stopped_twice = await reader.put(f"{SESSION}/stop", json={"stoppedAt": WRITTEN})
    blank = await reader.put(f"{SESSION}/summary", json={"text": " ", "writtenAt": WRITTEN})

    assert [
        (response.status_code, problem(response))
        for response in (conflict, too_early, backwards, stopped_twice, blank)
    ] == [
        (409, "reading_session_conflict"),
        (409, "reading_session_not_awaiting_summary"),
        (422, "reading_session_stopped_before_start"),
        (409, "reading_session_not_reading"),
        (422, "summary_blank"),
    ]


async def test_a_reading_session_needs_a_known_book(reader: httpx.AsyncClient) -> None:
    body = {"bookId": "018f4e9a-8c2d-7d4f-8e3b-6f7a8b9c0d1e", "startedAt": START}

    response = await reader.put(SESSION, json=body)

    assert (response.status_code, problem(response)) == (422, "book_unknown")


@pytest.mark.requirement("SES-004")
async def test_a_reading_session_of_another_account_is_unknown(
    wiring: Wiring, reader: httpx.AsyncClient
) -> None:
    _ = await started(reader)
    _ = await wiring.accounts.create("Elder", "parent", "open sesame")
    _ = await reader.post("/sign-in", json={"name": "Elder", "password": "open sesame"})

    response = await reader.get(SESSION)

    assert (response.status_code, problem(response)) == (404, "reading_session_unknown")


@pytest.mark.requirement("API-001")
async def test_a_moment_without_a_time_zone_is_malformed(reader: httpx.AsyncClient) -> None:
    book = await added_book(reader)

    response = await reader.put(
        SESSION, json={"bookId": str(book), "startedAt": "2026-03-14T16:00:00"}
    )

    assert (response.status_code, problem(response)) == (422, "request_malformed")


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("moment", [541, 541.5, "541", True, None])
async def test_a_moment_that_is_no_date_and_time_is_malformed(
    reader: httpx.AsyncClient, moment: object
) -> None:
    book = await added_book(reader)
    start = await reader.put(SESSION, json={"bookId": str(book), "startedAt": moment})
    _ = await reader.put(SESSION, json={"bookId": str(book), "startedAt": START})
    stop = await reader.put(f"{SESSION}/stop", json={"stoppedAt": moment})
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    summary = await reader.put(f"{SESSION}/summary", json={**SUMMARY, "writtenAt": moment})

    for response in (start, stop, summary):
        assert (response.status_code, problem(response)) == (422, "request_malformed")


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("moment", ["2026-03-14T16:00:00.123Z", "2026-03-14T17:00:00+01:00"])
async def test_a_moment_has_fractions_and_a_time_zone(
    reader: httpx.AsyncClient, moment: str
) -> None:
    book = await added_book(reader)

    response = await reader.put(SESSION, json={"bookId": str(book), "startedAt": moment})

    assert session(response).startedAt == datetime.fromisoformat(moment)


@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("page_count", ["48", True, 48.5])
async def test_a_page_count_that_is_no_whole_number_is_malformed(
    reader: httpx.AsyncClient, page_count: object
) -> None:
    body = {"title": "The Fox and the Crow", "language": "en", "pageCount": page_count}

    response = await reader.post("/books", json=body)

    assert (response.status_code, problem(response)) == (422, "request_malformed")


@pytest.mark.requirement("SES-008")
async def test_a_reader_hands_in_a_reading_session_without_a_summary(
    reader: httpx.AsyncClient,
) -> None:
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    body = {"completedAt": "2026-03-14T16:25:00Z"}

    handed_in = await reader.put(f"{SESSION}/completion", json=body)
    repeated = await reader.put(f"{SESSION}/completion", json=body)
    unfinished = await reader.get("/reading-sessions")
    discarded = await reader.delete(SESSION)

    assert session(handed_in).state == "completed"
    assert "summary" not in handed_in.json()
    assert "assessment" not in handed_in.json()
    assert repeated.json() == handed_in.json()
    assert unfinished.json() == {"readingSessions": []}
    assert problem(discarded) == "reading_session_completed"


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("SCORE-004")
async def test_a_summary_follows_a_hand_in_without_one(reader: httpx.AsyncClient) -> None:
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    body = {"completedAt": WRITTEN}
    without = session(await reader.put(f"{SESSION}/completion", json=body))

    added = session(await reader.put(f"{SESSION}/summary", json=SUMMARY))
    empty = await reader.put(f"{SESSION}/completion", json=body)

    assert without.earned == earned()
    assert added.earned == earned(summary=15)
    assert added.summary is not None
    assert added.summary.text == SUMMARY["text"]
    assert (empty.status_code, problem(empty)) == (409, "reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-022")
@pytest.mark.requirement("API-001")
async def test_a_summary_after_an_answer_is_refused_with_a_code(
    wiring: Wiring, reader: httpx.AsyncClient, page_reader: ScriptedPageReader
) -> None:
    page = ReadPage(number=12, text=LONG_PAGE, framing="whole", legibility="clear")
    page_reader.answer = ReadPages(pages=[page], model="a-model")
    _ = await started(reader)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    photo = {"photo": PHOTO, "mediaType": "image/jpeg", "takenAt": STOP}
    _ = await reader.put(SCAN, json=photo)
    _ = await reader.put(f"{SESSION}/completion", json={"completedAt": WRITTEN})
    _ = await reader.put(f"{SESSION}/assessment-request", json={"language": "en"})
    assert await wiring.assessment.assess_next()
    assessed = session(await reader.get(SESSION))
    assert assessed.questions is not None
    question = assessed.questions[0]
    _ = await reader.put(f"{SESSION}/answers/{question.id}", json={"option": question.rightOption})

    refused = await reader.put(f"{SESSION}/summary", json=SUMMARY)

    assert (refused.status_code, problem(refused)) == (409, "reading_session_not_awaiting_summary")


@pytest.mark.requirement("SES-002")
@pytest.mark.requirement("API-001")
async def test_a_refused_hand_in_names_the_reason_as_a_code(reader: httpx.AsyncClient) -> None:
    _ = await started(reader)
    body = {"completedAt": "2026-03-14T16:10:00Z"}

    while_reading = await reader.put(f"{SESSION}/completion", json=body)
    _ = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    early = await reader.put(f"{SESSION}/completion", json=body)

    assert (while_reading.status_code, problem(while_reading)) == (
        409,
        "reading_session_not_awaiting_summary",
    )
    assert (early.status_code, problem(early)) == (422, "reading_session_completed_before_stop")


@pytest.mark.requirement("SES-014")
@pytest.mark.parametrize(
    ("last", "body"),
    [("summary", SUMMARY), ("completion", {"completedAt": WRITTEN})],
    ids=["with a summary", "without one"],
)
async def test_every_answer_about_a_reading_session_holds_the_goals_of_its_start(
    reader: httpx.AsyncClient, last: str, body: dict[str, str]
) -> None:
    book = await added_book(reader)
    start = {"bookId": str(book), "startedAt": START, "goals": ["reading_speed", "vocabulary"]}
    goals = ["vocabulary", "reading_speed"]

    began = await reader.put(SESSION, json=start)
    repeated = await reader.put(SESSION, json={**start, "goals": ["comprehension"]})
    stopped = await reader.put(f"{SESSION}/stop", json={"stoppedAt": STOP})
    listed = await reader.get("/reading-sessions")
    completed = await reader.put(f"{SESSION}/{last}", json=body)
    read = await reader.get(SESSION)

    assert [session(each).goals for each in (began, repeated, stopped, completed, read)] == [
        goals
    ] * 5
    unfinished = models.ReadingSessionList.model_validate_json(listed.content)
    assert [each.goals for each in unfinished.readingSessions] == [goals]


@pytest.mark.requirement("SES-014")
@pytest.mark.parametrize("given", [{}, {"goals": []}], ids=["left out", "empty"])
async def test_a_start_without_goals_answers_without_the_property(
    reader: httpx.AsyncClient, given: dict[str, list[str]]
) -> None:
    book = await added_book(reader)

    began = await reader.put(SESSION, json={"bookId": str(book), "startedAt": START, **given})

    assert session(began).goals is None
    assert "goals" not in began.json()


@pytest.mark.requirement("SES-014")
@pytest.mark.requirement("API-001")
@pytest.mark.parametrize("goals", [["spelling"], None], ids=["unknown skill", "null"])
async def test_a_start_with_goals_outside_the_contract_is_refused(
    reader: httpx.AsyncClient, goals: list[str] | None
) -> None:
    book = await added_book(reader)
    body = {"bookId": str(book), "startedAt": START, "goals": goals}

    refused = await reader.put(SESSION, json=body)

    assert (refused.status_code, problem(refused)) == (422, "request_malformed")
    assert (await reader.get(SESSION)).status_code == httpx.codes.NOT_FOUND
