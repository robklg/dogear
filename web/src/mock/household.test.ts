import { expect, test } from "vitest";

import * as api from "../api";
import { getDogearMock } from "../api/generated/client.msw";
import { fakeStorage } from "../test/fakes";
import { mockApi } from "../test/setup";
import { mockHouseholdHandlers } from "./household";
import { knownLanguage } from "./language";

const first = "00000000-0000-4000-8000-000000000001";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const later = "2026-03-14T16:30:00.000Z";
const summary = { text: "A fox outwits a crow.", writtenAt };
const notSignedIn = { kind: "notSignedIn" };

const PAGE = { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" as const };
const TAKEN = "2026-03-14T16:21:00.000Z";

function rejected(code: string): { readonly kind: string; readonly code: string } {
  return { kind: "rejected", code };
}

/** Load the page of a browser tab: the household answers from what the tab stored. */
function loadPage(storage = fakeStorage()): ReturnType<typeof fakeStorage> {
  mockApi.use(...mockHouseholdHandlers(storage));
  return storage;
}

async function signIn(name: string): Promise<string> {
  const answer = await api.signIn({ name, password: "any password" });
  return answer.kind === "confirmed" ? answer.data.id : answer.kind;
}

async function addFox(): Promise<string> {
  const answer = await api.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") });
  return answer.kind === "confirmed" ? answer.data.id : answer.kind;
}

/** The household with Bookworm signed in and reading the one book. */
async function reading(): Promise<{ readonly storage: ReturnType<typeof fakeStorage>; readonly bookId: string }> {
  const storage = loadPage();
  await signIn("Bookworm");
  const bookId = await addFox();
  await api.startReadingSession(first, { bookId, startedAt });
  return { storage, bookId };
}

async function recorded(): Promise<unknown> {
  const answer = await api.getReadingSession(first);
  return answer.kind === "confirmed" ? answer.data : answer;
}

// Kubernetes asks these of a running instance. The browser app does not.
const aboutTheInstance = ["GET */health", "GET */readiness"];

test("the household answers every operation of the HTTP contract that the browser app calls", () => {
  const operations = getDogearMock().map((handler) => handler.info.header);
  const answered = mockHouseholdHandlers(fakeStorage()).map((handler) => handler.info.header);

  expect(
    [...answered, ...aboutTheInstance].sort(),
    "Answer each operation of api/openapi.yaml in the mock household, as the core server does.",
  ).toEqual(operations.sort());
});

test("nothing is answered before an account signs in", async () => {
  const handlers = mockHouseholdHandlers(fakeStorage());
  mockApi.use(...handlers);

  expect(await api.getAccount()).toEqual(notSignedIn);
  expect(await api.listBooks()).toEqual(notSignedIn);
  expect(await api.getReadingOfReader(first)).toEqual(notSignedIn);
  expect(await api.getStatisticsOfReader(first)).toEqual(notSignedIn);
  expect(await api.listReadingSessionsOfReader(first, 1)).toEqual(notSignedIn);
  expect(await api.listBooksOfReader(first)).toEqual(notSignedIn);
  expect(await api.getReadingSessionOfReader(first, first)).toEqual(notSignedIn);
  expect(await api.addBook({ title: "The Fox and the Crow", language: knownLanguage("en") })).toEqual(notSignedIn);
  expect(await api.searchBooks({ text: "fox", page: 1 })).toEqual(notSignedIn);
  expect(await api.recognisePhoto({ bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" })).toEqual(notSignedIn);
  expect(await api.recogniseText("fox by Aesop")).toEqual(notSignedIn);
  expect((await fetch(api.bookCoverUrl(first))).status).toBe(401);
  expect((await fetch(api.catalogueCoverUrl("8461797"))).status).toBe(401);
  expect(await api.startReadingSession(first, { bookId: first, startedAt })).toEqual(notSignedIn);
  expect(await api.stopReading(first, { stoppedAt })).toEqual(notSignedIn);
  expect(await api.submitSummary(first, summary)).toEqual(notSignedIn);
  expect(await api.getReadingSession(first)).toEqual(notSignedIn);
  expect(await api.listAccounts()).toEqual(notSignedIn);
  expect(await api.setBookLanguages(first, [knownLanguage("en")])).toEqual(notSignedIn);
  expect(await api.scanPages(first, first, PAGE, TAKEN)).toEqual(notSignedIn);
  expect(await api.removeScan(first, first)).toEqual(notSignedIn);
  expect(await api.finishBook(first, { finishedAt: startedAt })).toEqual(notSignedIn);
  expect(await api.listUnfinishedReadingSessions()).toEqual(notSignedIn);
  expect(await api.discardReadingSession(first)).toEqual(notSignedIn);
  expect(await api.deleteBook(first)).toEqual(notSignedIn);
  expect(await api.getBalance()).toEqual(notSignedIn);
  expect(await api.askChallenge("2026-03-14")).toEqual(notSignedIn);
  expect(await api.answerChallenge(first, { choice: "skipped", answeredAt: startedAt })).toEqual(notSignedIn);
  expect(await api.answerChallengeQuestion(first, first, { option: 0 })).toEqual(notSignedIn);
  expect(await api.getStatistics()).toEqual(notSignedIn);
  expect(await api.listDaysRead()).toEqual(notSignedIn);
  expect(await api.recordTimer(first, [{ startedAt }])).toEqual(notSignedIn);
  expect(await api.suggestWords(first)).toEqual(notSignedIn);
  expect(await api.listUnknownWords(1)).toEqual(notSignedIn);
  expect(await api.setTier(first, {})).toEqual(notSignedIn);
  expect(await api.setAppLanguage(first, null)).toEqual(notSignedIn);
  expect(await api.setGoals(["vocabulary"])).toEqual(notSignedIn);
  expect(await api.setTheme(null)).toEqual(notSignedIn);
  expect(await api.listThemes()).toEqual(notSignedIn);
  expect(await api.buyTheme("meadow", 700)).toEqual(notSignedIn);
  expect(await api.completeWithoutSummary(first, { completedAt: writtenAt })).toEqual(notSignedIn);
  expect(await api.listBookmarks()).toEqual(notSignedIn);
  expect(await api.listFinishedBooks()).toEqual(notSignedIn);
  expect(await api.getBookProgress(first)).toEqual(notSignedIn);
  expect(await api.tellAgain(first, knownLanguage("en"))).toEqual(notSignedIn);
  expect(await api.requestAssessment(first, { language: "en" })).toEqual(notSignedIn);
  expect(await api.answerQuestion(first, first, { option: 0 })).toEqual(notSignedIn);
  expect(await api.stateReadingTime(first, { minutes: 1 })).toEqual(notSignedIn);
  const notAsked = handlers.filter((handler) => !handler.isUsed).map((handler) => handler.info.header);
  expect(
    notAsked,
    "Ask a new handler of the mock household above, and test what it answers with a sign-in.",
  ).toEqual(["POST */sign-in", "POST */sign-out"]);
});

test("SCREEN-077 the household offers no challenge of its own, and knows none to answer", async () => {
  loadPage();
  await signIn("Bookworm");

  expect(await api.askChallenge("2026-03-14")).toEqual({ kind: "confirmed", data: {} });
  expect(await api.answerChallenge(first, { choice: "accepted", answeredAt: startedAt })).toEqual(
    rejected("challenge_unknown"),
  );
  expect(await api.answerChallengeQuestion(first, first, { option: 0 })).toEqual(rejected("challenge_unknown"));
});

test("a page that is loaded again finds the sign-in, the books and the reading sessions", async () => {
  const { storage, bookId } = await reading();

  loadPage(storage);

  expect(await api.getAccount()).toMatchObject({ kind: "confirmed", data: { name: "Bookworm" } });
  expect(await api.listBooks()).toMatchObject({ kind: "confirmed", data: [{ id: bookId }] });
  expect(await recorded()).toEqual({ id: first, bookId, state: "reading", startedAt });
});

test("a sign-out ends the sign-in, also after the page is loaded again", async () => {
  const { storage } = await reading();

  await api.signOut();
  loadPage(storage);

  expect(await api.getAccount()).toEqual(notSignedIn);
});

test("a parent sets the tier of a reader, and only a parent is told the birth date", async () => {
  loadPage();
  const bookworm = await signIn("Bookworm");
  await signIn("Parent");

  const set = await api.setTier(bookworm, { birthDate: `${String(new Date().getFullYear() - 5)}-01-01` });

  expect(set).toMatchObject({ kind: "confirmed", data: { tier: "starter", tierByAge: "starter" } });
  await signIn("Bookworm");
  const own = await api.getAccount();
  expect(own).toMatchObject({ kind: "confirmed", data: { tier: "starter" } });
  expect(own.kind === "confirmed" ? Object.keys(own.data) : []).not.toContain("birthDate");
});

test("a stopped reading session is handed in without a summary, and gets no score", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });

  expect(await api.completeWithoutSummary(first, { completedAt: writtenAt })).toMatchObject({ kind: "confirmed" });
  expect(await api.completeWithoutSummary(first, { completedAt: writtenAt })).toMatchObject({ kind: "confirmed" });
  expect(await api.completeWithoutSummary(first, { completedAt: later })).toEqual(
    rejected("reading_session_not_awaiting_summary"),
  );
  await recorded();
  expect(await recorded()).toMatchObject({ state: "completed" });
  expect(await recorded()).not.toHaveProperty("assessment");
});

test("a handed-in reading session takes a stated reading time up to its timer", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  await api.submitSummary(first, summary);
  const timer = Math.floor((Date.parse(stoppedAt) - Date.parse(startedAt)) / 60_000);

  expect(await api.stateReadingTime(first, { minutes: timer })).toMatchObject({ kind: "confirmed" });
  expect(await api.stateReadingTime(first, { minutes: timer + 1 })).toEqual({
    kind: "rejected",
    code: "reading_time_too_long",
  });
});

test("two names are two accounts, and a name is the same account every time", async () => {
  loadPage();

  const bookworm = await signIn("Bookworm");
  const storyteller = await signIn("Storyteller");

  expect(storyteller).not.toBe(bookworm);
  expect(await signIn("Bookworm")).toBe(bookworm);
  expect(bookworm).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});

test("BOOK-016 a book and a reading session are those of their account", async () => {
  const { bookId } = await reading();

  await signIn("Storyteller");

  expect(await api.listBooks()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  expect(await api.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
  expect(await api.startReadingSession(first, { bookId, startedAt })).toEqual(rejected("book_unknown"));
});

test("BOOK-016 a parent sees no book of a reader, and neither reads nor finishes it", async () => {
  loadPage();
  await signIn("Bookworm");
  const bookId = await addFox();
  await signIn("parent");

  expect(await api.listBooks()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.startReadingSession(first, { bookId, startedAt })).toEqual(rejected("book_unknown"));
  expect(await api.finishBook(bookId, { finishedAt: later })).toEqual(rejected("book_unknown"));
});

test("BOOK-017 the household deletes a book with little read in it", async () => {
  const { bookId } = await reading();

  expect(await api.deleteBook(bookId)).toEqual({ kind: "confirmed", data: undefined });
  expect(await api.listBooks()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.deleteBook(bookId)).toEqual({ kind: "rejected", code: "book_unknown" });
});

test("a reading session goes from reading over awaiting a summary to completed", async () => {
  const { bookId } = await reading();

  expect(await api.stopReading(first, { stoppedAt })).toMatchObject({ kind: "confirmed", data: { id: first } });
  expect(await recorded()).toEqual({ id: first, bookId, state: "awaiting_summary", startedAt, stoppedAt });
  expect(await api.submitSummary(first, summary)).toMatchObject({ kind: "confirmed", data: { id: first } });
  // Until the device tells that the pages are complete, a photo can still come: the time counts.
  const earned = {
    points: 55,
    parts: [
      { key: "reading", points: 40 },
      { key: "summary", points: 15 },
    ],
  };
  const handedIn = { questionsAwaited: true, score: { unit: "points", amount: 55 }, earned };
  expect(await recorded()).toEqual({ id: first, bookId, state: "completed", startedAt, stoppedAt, summary, ...handedIn });
});

test("the questions of a reading session with complete pages are there at the second request", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  await api.submitSummary(first, summary);
  await api.scanPages(first, first, PAGE, TAKEN);
  await api.requestAssessment(first, { language: "en" });

  expect(await recorded()).not.toHaveProperty("questions");
  const { questions } = (await recorded()) as { readonly questions: readonly { readonly id: string }[] };
  expect(questions).toHaveLength(3);
  const answered = await api.answerQuestion(first, questions[0]?.id ?? "", { option: 0 });
  expect(answered).toMatchObject({ kind: "confirmed", data: { questions: [{ chosenOption: 0 }, {}, {}] } });
});

test("a write of a reading session that was never started is rejected as unknown", async () => {
  loadPage();
  await signIn("Bookworm");

  expect(await api.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
  expect(await api.submitSummary(first, summary)).toEqual(rejected("reading_session_unknown"));
  expect(await api.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
});

test("a start again with the same content is answered with the recorded state, and another start is a conflict", async () => {
  const { bookId } = await reading();
  await api.stopReading(first, { stoppedAt });

  expect(await api.startReadingSession(first, { bookId, startedAt: "2026-03-14T16:00:00Z" })).toMatchObject({
    kind: "confirmed",
    data: { id: first },
  });
  expect(await recorded()).toMatchObject({ state: "awaiting_summary" });
  expect(await api.startReadingSession(first, { bookId, startedAt: later })).toEqual(
    rejected("reading_session_conflict"),
  );
  expect(await api.startReadingSession(first, { bookId: first, startedAt })).toEqual(
    rejected("book_unknown"),
  );
});

test("a stop again at the same moment is answered with the recorded state until the summary, and a stop at another moment is rejected", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });

  expect(await api.stopReading(first, { stoppedAt })).toMatchObject({ kind: "confirmed" });
  expect(await api.stopReading(first, { stoppedAt: later })).toEqual(rejected("reading_session_not_reading"));
  expect(await recorded()).toMatchObject({ state: "awaiting_summary", stoppedAt });

  await api.submitSummary(first, summary);
  expect(await api.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_not_reading"));
  expect(await recorded()).toMatchObject({ state: "completed" });
});

test("the pages of a stopped reading session are read once, and it then names its words", async () => {
  const { bookId } = await reading();
  expect(await api.scanPages(first, first, PAGE, TAKEN)).toEqual(rejected("reading_session_not_stopped"));
  await api.stopReading(first, { stoppedAt });

  const read = { kind: "confirmed", data: { pages: [{ number: 12, words: 11 }] } };
  expect(await api.scanPages(first, first, PAGE, TAKEN)).toEqual(read);
  expect(await api.scanPages(first, first, PAGE, TAKEN)).toEqual(read);
  expect(await recorded()).toMatchObject({ wordsRead: 11, lastPage: 12 });
  expect(await api.removeScan(first, first)).toMatchObject({ kind: "confirmed" });
  expect(await api.removeScan(first, first)).toMatchObject({ kind: "confirmed" });
  expect(await recorded()).not.toHaveProperty("wordsRead");
  expect(await api.scanPages(first, first, PAGE, TAKEN)).toEqual({ kind: "confirmed", data: { pages: [] } });
  expect(await api.finishBook(bookId, { finishedAt: writtenAt })).toMatchObject({ kind: "confirmed" });
  expect(await api.finishBook(first, { finishedAt: writtenAt })).toEqual(rejected("book_unknown"));
});

test("SCAN-046 each photo tells which page it gives, until it is taken again", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  const [second, third] = ["00000000-0000-4000-8000-000000000002", "00000000-0000-4000-8000-000000000003"] as const;
  const given = { given: true, number: 12 };

  await api.scanPages(first, first, PAGE, TAKEN);
  await api.scanPages(first, second, PAGE, TAKEN);
  expect(await recorded()).toMatchObject({
    photoPages: [
      { scanId: first, pages: [given] },
      { scanId: second, pages: [{ ...given, reason: "cut_off" }] },
    ],
  });

  await api.scanPages(first, third, PAGE, writtenAt, second);

  expect(await recorded()).toMatchObject({
    photoPages: [
      { scanId: first, pages: [given] },
      { scanId: second, pages: [{ given: false, number: 12 }] },
      { scanId: third, pages: [given] },
    ],
  });
});

test("the second photo of the pages is named to take again, until its retake or its removal", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  const [second, third] = ["00000000-0000-4000-8000-000000000002", "00000000-0000-4000-8000-000000000003"] as const;

  await api.scanPages(first, first, PAGE, TAKEN);
  expect(await recorded()).not.toHaveProperty("photosToRetake");
  await api.scanPages(first, second, PAGE, TAKEN);
  expect(await recorded()).toMatchObject({ photosToRetake: [{ scanId: second, reason: "cut_off" }] });

  expect(await recorded()).not.toHaveProperty("photosNotUsed");

  await api.scanPages(first, third, PAGE, writtenAt, second);
  expect(await recorded()).not.toHaveProperty("photosToRetake");
  expect(await recorded()).toMatchObject({ photosNotUsed: [second] });

  await api.removeScan(first, third);
  expect(await recorded()).toMatchObject({ photosToRetake: [{ scanId: second, reason: "cut_off" }] });
  expect(await recorded()).not.toHaveProperty("photosNotUsed");
});

test("an unfinished reading session is listed for its account until it is discarded, and its identifier starts no other", async () => {
  const { bookId } = await reading();
  await api.stopReading(first, { stoppedAt });

  expect(await api.listUnfinishedReadingSessions()).toMatchObject({ kind: "confirmed", data: [{ id: first }] });
  await signIn("Storyteller");
  expect(await api.listUnfinishedReadingSessions()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.discardReadingSession(first)).toEqual(rejected("reading_session_unknown"));

  await signIn("Bookworm");
  expect(await api.discardReadingSession(first)).toMatchObject({ kind: "confirmed" });
  expect(await api.discardReadingSession(first)).toMatchObject({ kind: "confirmed" });
  expect(await api.listUnfinishedReadingSessions()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.startReadingSession(first, { bookId, startedAt })).toEqual(rejected("reading_session_discarded"));
});

test("a handed-in reading session is the bookmark of its book until the book is finished", async () => {
  const { bookId } = await reading();
  await api.stopReading(first, { stoppedAt });
  expect(await api.listBookmarks()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.tellAgain(first, knownLanguage("en"))).toEqual(rejected("reading_session_not_completed"));
  await api.submitSummary(first, summary);

  expect(await api.listBookmarks()).toMatchObject({
    kind: "confirmed",
    data: [{ bookId, readingSessionId: first, hasStory: false }],
  });
  expect(await api.tellAgain(first, knownLanguage("en"))).toEqual({ kind: "confirmed", data: { language: "en" } });

  await api.finishBook(bookId, { finishedAt: later });
  expect(await api.listBookmarks()).toEqual({ kind: "confirmed", data: [] });
});

test("SES-012 SES-013 a finished book is listed with the statistics of its reading", async () => {
  const { bookId } = await reading();
  await api.stopReading(first, { stoppedAt });
  await api.submitSummary(first, summary);
  expect(await api.listFinishedBooks()).toEqual({ kind: "confirmed", data: [] });

  await api.finishBook(bookId, { finishedAt: later });

  expect(await api.listFinishedBooks()).toMatchObject({
    kind: "confirmed",
    data: [
      {
        bookId,
        finishedAt: later,
        statistics: [{ key: "reading_sessions", value: 1 }, {}, {}, {}, { key: "days_read", value: 1 }],
      },
    ],
  });
});

test("a completed reading session is neither listed nor discarded", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  await api.submitSummary(first, summary);

  expect(await api.listUnfinishedReadingSessions()).toEqual({ kind: "confirmed", data: [] });
  expect(await api.discardReadingSession(first)).toEqual(rejected("reading_session_completed"));
  expect(await recorded()).toMatchObject({ state: "completed" });
});

test("a summary of a reading session that is not stopped is rejected", async () => {
  await reading();

  expect(await api.submitSummary(first, summary)).toEqual(rejected("reading_session_not_awaiting_summary"));
  expect(await recorded()).toMatchObject({ state: "reading" });
});

test("a summary again with the same content is answered with the recorded state, and another summary is rejected", async () => {
  await reading();
  await api.stopReading(first, { stoppedAt });
  await api.submitSummary(first, summary);

  expect(await api.submitSummary(first, summary)).toMatchObject({ kind: "confirmed" });
  expect(await api.submitSummary(first, { text: "A crow outwits a fox.", writtenAt })).toEqual(
    rejected("reading_session_not_awaiting_summary"),
  );
  expect(await api.submitSummary(first, { ...summary, writtenAt: later })).toEqual(
    rejected("reading_session_not_awaiting_summary"),
  );
  expect(await recorded()).toMatchObject({ summary });
});

test("a stored household that cannot be read is an empty household", async () => {
  const storage = fakeStorage();
  storage.setItem("dogear.mock.household", "{ not a household");
  loadPage(storage);

  expect(await api.getAccount()).toEqual(notSignedIn);
  expect(await signIn("Bookworm")).toHaveLength(36);
  expect(await api.listBooks()).toEqual({ kind: "confirmed", data: [] });
});

function isJpeg(bytes: Uint8Array): boolean {
  return bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff;
}

test("the cover of a candidate and the cover of a book that was added with it are JPEG pictures", async () => {
  loadPage();
  await signIn("Bookworm");
  const answer = await api.searchBooks({ text: "fox", page: 1 });
  const coverId = (answer.kind === "confirmed" ? answer.data.candidates[0]?.coverId : undefined) ?? "";
  const added = await api.addBook({ title: "The Fox and the Crow", language: knownLanguage("en"), coverId });
  const bookId = added.kind === "confirmed" ? added.data.id : added.kind;

  const ofCandidate = await fetch(api.catalogueCoverUrl(coverId));
  const ofBook = await fetch(api.bookCoverUrl(bookId));

  expect([ofCandidate.status, ofCandidate.headers.get("content-type")]).toEqual([200, "image/jpeg"]);
  expect([ofBook.status, ofBook.headers.get("content-type")]).toEqual([200, "image/jpeg"]);
  expect(isJpeg(new Uint8Array(await ofBook.arrayBuffer()))).toBe(true);
});

test("an unknown cover is answered with its code and the status 404", async () => {
  loadPage();
  await signIn("Bookworm");
  const withoutCover = await addFox();

  const ofBook = await fetch(api.bookCoverUrl(withoutCover));
  const ofCandidate = await fetch(api.catalogueCoverUrl("1"));

  expect([ofBook.status, await ofBook.json()]).toEqual([404, { code: "book_cover_unknown" }]);
  expect([ofCandidate.status, await ofCandidate.json()]).toEqual([404, { code: "book_cover_unknown" }]);
});

test("a search for the outage word is answered with the status 503 that the browser app reads as a rejection", async () => {
  loadPage();
  await signIn("Bookworm");

  expect(await api.searchBooks({ text: "outage", page: 1 })).toEqual(rejected("book_catalogue_unavailable"));
});

test("a stored household of an earlier session has accounts without goals", async () => {
  const storage = fakeStorage();
  const account = { id: "00000000-0000-4000-8000-00000000000a", name: "Bookworm", role: "reader", bookLanguages: [] };
  storage.setItem(
    "dogear.mock.household",
    JSON.stringify({ signedIn: account, accounts: [account], books: [], readingSessions: [] }),
  );
  loadPage(storage);

  const answer = await api.getAccount();

  expect(answer).toMatchObject({ kind: "confirmed", data: { goals: [] } });
});

test("a stored household of an earlier session, whose books have no cover property, still lists them", async () => {
  const storage = fakeStorage();
  const bookId = "00000000-0000-4000-9000-000000000001";
  storage.setItem(
    "dogear.mock.household",
    JSON.stringify({
      signedIn: { id: "00000000-0000-4000-8000-00000000000a", name: "Bookworm", role: "reader" },
      books: [{ id: bookId, title: "The Fox and the Crow", language: "en" }],
      readingSessions: [],
    }),
  );
  loadPage(storage);

  expect(await api.listBooks()).toEqual({
    kind: "confirmed",
    data: [{ id: bookId, title: "The Fox and the Crow", language: "en", hasCover: false }],
  });
});
