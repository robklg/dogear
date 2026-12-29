import { http, HttpResponse } from "msw";
import { describe, expect, test, vi, type MockInstance } from "vitest";

import { takeFaults } from "../logic/faults";
import { problemCodes, roles } from "../logic/ports";
import { mockApi } from "../test/setup";
import {
  getAddBookMockHandler,
  getGetAccountMockHandler,
  getGetReadingSessionMockHandler,
  getListBooksMockHandler,
  getRecogniseBookPhotoMockHandler,
  getRecogniseTextMockHandler,
  getSearchBooksMockHandler,
  getSignInMockHandler,
  getStartReadingSessionMockHandler,
  getStopReadingMockHandler,
  getSubmitSummaryMockHandler,
} from "./generated/client.msw";
import { AccountRole, ProblemCode } from "./generated/client.schemas";
import * as api from ".";
import {
  addBook,
  bookCoverUrl,
  catalogueCoverUrl,
  getAccount,
  getBookCover,
  listAccounts,
  setBookLanguages,
  setTier,
  getReadingOfReader,
  getReadingSessionOfReader,
  getStatisticsOfReader,
  listBooksOfReader,
  listReadingSessionsOfReader,
  setAppLanguage,
  setGoals,
  setTheme,
completeWithoutSummary,
  getReadingSession,
  listBooks,
  recognisePhoto,
  recogniseText,
  searchBooks,
  signIn,
  signOut,
  startReadingSession,
  stopReading,
  submitSummary,
  removeScan,
  scanPages,
  finishBook,
  discardReadingSession,
  deleteBook,
  getBookProgress,
  listBookmarks,
  listFinishedBooks,
  tellAgain,
  listUnfinishedReadingSessions,
  requestAssessment,
  answerQuestion,
  stateReadingTime,
  getBalance,
  getStatistics,
  suggestWords,
  listUnknownWords,
} from ".";
import { knownLanguage } from "../mock/language";
import { withOffset } from "./moment";

const challengeId = "00000000-0000-4000-8000-0000000000c1";
const challenge = {
  id: challengeId,
  kind: "weekly_reading_time",
  state: "offered",
  points: 40,
  target: 125,
  lastDay: "2026-03-20",
};

describe("SCREEN-077 the operations of a challenge", () => {
  test("the challenge of a day is asked for with that date", async () => {
    let body: unknown;
    mockApi.use(
      http.post("*/challenge", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ challenge });
      }),
    );

    expect(await api.askChallenge("2026-03-14")).toEqual({ kind: "confirmed", data: { challenge } });
    expect(body).toEqual({ day: "2026-03-14" });
  });

  test("an answer to an offer carries the offset of the device", async () => {
    let body: unknown;
    mockApi.use(
      http.put(`*/challenges/${challengeId}/answer`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({});
      }),
    );
    const answeredAt = "2026-03-14T16:00:00.000Z";

    const answer = await api.answerChallenge(challengeId, { choice: "skipped", answeredAt });

    expect(answer).toEqual({ kind: "confirmed", data: {} });
    expect(body).toEqual({
      choice: "skipped",
      answeredAt: withOffset(answeredAt, -new Date(answeredAt).getTimezoneOffset()),
    });
  });

  test.each(["challenge_unknown", "challenge_answered", "challenge_replaced"])(
    "the refusal %s is told by its code",
    async (code) => {
      mockApi.use(http.put("*/challenges/*", () => HttpResponse.json({ code }, { status: 409 })));

      const answer = await api.answerChallengeQuestion(challengeId, challengeId, { option: 1 });

      expect(answer).toEqual({ kind: "rejected", code });
    },
  );
});

describe("SCREEN-083 the themes", () => {
  const list = {
    points: 240,
    themes: [
      { theme: "meadow", owned: false, price: 700 },
      { theme: "campfire", owned: false, condition: { kind: "streak_days", target: 30, reached: 12 } },
    ],
  };

  test("the themes of the account come with its balance", async () => {
    mockApi.use(http.get("*/account/themes", () => HttpResponse.json(list)));

    expect(await api.listThemes()).toEqual({ kind: "confirmed", data: list });
  });

  test("SCREEN-085 a purchase carries the theme and the confirmed price, and is answered with the list", async () => {
    let body: unknown;
    mockApi.use(
      http.post("*/account/themes", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(list);
      }),
    );

    expect(await api.buyTheme("meadow", 700)).toEqual({ kind: "confirmed", data: list });
    expect(body).toEqual({ theme: "meadow", price: 700 });
  });

  test.each(["theme_owned", "theme_not_for_sale", "balance_too_low"])("a purchase refused with %s", async (code) => {
    mockApi.use(http.post("*/account/themes", () => HttpResponse.json({ code }, { status: 409 })));

    expect(await api.buyTheme("meadow", 700)).toEqual({ kind: "rejected", code });
  });

  test("a theme and a condition that the app does not know are confirmed", async () => {
    const later = {
      points: 0,
      themes: [{ theme: "sepia", owned: false, condition: { kind: "pages", target: 9, reached: 0 } }],
    };
    mockApi.use(http.get("*/account/themes", () => HttpResponse.json(later)));

    expect(await api.listThemes()).toEqual({ kind: "confirmed", data: later });
  });

  test("an answer outside the contract is a failure", async () => {
    mockApi.use(http.get("*/account/themes", () => HttpResponse.json({ points: -1, themes: [] })));
    takeFaults();

    expect(await api.listThemes()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "listThemes", status: 200 }]);
  });
});

const readingSessionId = "00000000-0000-4000-8000-000000000001";
const bookId = "00000000-0000-4000-8000-00000000000b";
const account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader" as const,
  bookLanguages: ["en"],
  tier: "navigator" as const,
  goals: ["comprehension"],
};
const book = { id: bookId, title: "The Fox and the Crow", language: "en", pageCount: 48, hasCover: false };
const candidate = {
  title: "The Fox and the Crow",
  author: "Aesop",
  authors: ["Aesop"],
  language: "en",
  pageCount: 48,
  otherPageCounts: [52],
  coverId: "8461797",
};
const credentials = { name: "bookworm", password: "correct horse battery staple" };
const start = { bookId, startedAt: "2026-03-14T16:00:00.000Z" };
// As the device sends it: the same moment with its offset at that moment.
const sentStart = withOffset(start.startedAt, -new Date(start.startedAt).getTimezoneOffset());
const stop = { stoppedAt: "2026-03-14T16:20:00.000Z" };
const summary = { text: "A fox outwits a crow.", writtenAt: "2026-03-14T16:25:00.000Z" };
const reading = { id: readingSessionId, state: "reading", ...start } as const;
const awaitingSummary = { ...reading, ...stop, state: "awaiting_summary" } as const;
const completed = { ...awaitingSummary, state: "completed", summary, assessment: { score: 70 } } as const;

const requests = [
  ["signIn", "post", "*/sign-in", async () => signIn(credentials)],
  ["signOut", "post", "*/sign-out", async () => signOut()],
  ["getAccount", "get", "*/account", async () => getAccount()],
  ["listAccounts", "get", "*/accounts", async () => listAccounts()],
  [
    "setBookLanguages",
    "put",
    "*/accounts/:id/book-languages",
    async () => setBookLanguages(account.id, [knownLanguage("en")]),
  ],
  ["setTier", "put", "*/accounts/:id/tier", async () => setTier(account.id, { birthDate: "2018-03-14" })],
  ["getReadingOfReader", "get", "*/accounts/:id/reading", async () => getReadingOfReader(account.id)],
  ["getStatisticsOfReader", "get", "*/accounts/:id/statistics", async () => getStatisticsOfReader(account.id)],
  [
    "listReadingSessionsOfReader",
    "get",
    "*/accounts/:id/reading-sessions",
    async () => listReadingSessionsOfReader(account.id, 1),
  ],
  ["listBooksOfReader", "get", "*/accounts/:id/books", async () => listBooksOfReader(account.id)],
  [
    "getReadingSessionOfReader",
    "get",
    "*/accounts/:id/reading-sessions/:readingSessionId",
    async () => getReadingSessionOfReader(account.id, readingSessionId),
  ],
  [
    "setAppLanguage",
    "put",
    "*/accounts/:id/app-language",
    async () => setAppLanguage(account.id, knownLanguage("nl")),
  ],
  ["setGoals", "put", "*/account/goals", async () => setGoals(["comprehension"])],
  ["setTheme", "put", "*/account/theme", async () => setTheme("dark")],
  [
    "completeWithoutSummary",
    "put",
    "*/reading-sessions/:id/completion",
    async () => completeWithoutSummary(readingSessionId, { completedAt: summary.writtenAt }),
  ],
  ["listBooks", "get", "*/books", async () => listBooks()],
  ["addBook", "post", "*/books", async () => addBook({ title: book.title, language: book.language })],
  ["getBookCover", "get", "*/books/:id/cover", async () => getBookCover(bookId)],
  ["searchBooks", "post", "*/book-searches", async () => searchBooks({ text: "The Fox and the Crow", page: 1 })],
  [
    "recognisePhoto",
    "post",
    "*/books/photo-recognitions",
    async () => recognisePhoto({ bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" }),
  ],
  ["recogniseText", "post", "*/text-recognitions", async () => recogniseText("The Fox and the Crow by Aesop")],
  [
    "startReadingSession",
    "put",
    "*/reading-sessions/:id",
    async () => startReadingSession(readingSessionId, start),
  ],
  ["stopReading", "put", "*/reading-sessions/:id/stop", async () => stopReading(readingSessionId, stop)],
  [
    "submitSummary",
    "put",
    "*/reading-sessions/:id/summary",
    async () => submitSummary(readingSessionId, summary),
  ],
  ["getReadingSession", "get", "*/reading-sessions/:id", async () => getReadingSession(readingSessionId)],
  [
    "scanPages",
    "put",
    "*/reading-sessions/:id/scans/:scanId",
    async () =>
      scanPages(
        readingSessionId,
        readingSessionId,
        { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" },
        "2026-03-14T16:21:00.000Z",
      ),
  ],
  [
    "removeScan",
    "delete",
    "*/reading-sessions/:id/scans/:scanId",
    async () => removeScan(readingSessionId, readingSessionId),
  ],
  [
    "finishBook",
    "put",
    "*/books/:id/finished",
    async () => finishBook(book.id, { finishedAt: "2026-03-14T16:30:00Z" }),
  ],
  [
    "requestAssessment",
    "put",
    "*/reading-sessions/:id/assessment-request",
    async () => requestAssessment(readingSessionId, { language: "en" }),
  ],
  [
    "answerQuestion",
    "put",
    "*/reading-sessions/:id/answers/:question",
    async () => answerQuestion(readingSessionId, bookId, { option: 1 }),
  ],
  [
    "stateReadingTime",
    "put",
    "*/reading-sessions/:id/reading-time",
    async () => stateReadingTime(readingSessionId, { minutes: 1 }),
  ],
  [
    "listUnfinishedReadingSessions",
    "get",
    "*/reading-sessions",
    async () => listUnfinishedReadingSessions(),
  ],
  [
    "discardReadingSession",
    "delete",
    "*/reading-sessions/:id",
    async () => discardReadingSession(readingSessionId),
  ],
  ["deleteBook", "delete", "*/books/:id", async () => deleteBook(book.id)],
  ["listBookmarks", "get", "*/bookmarks", async () => listBookmarks()],
  ["getBalance", "get", "*/balance", async () => getBalance()],
  ["listThemes", "get", "*/account/themes", async () => api.listThemes()],
  ["buyTheme", "post", "*/account/themes", async () => api.buyTheme("meadow", 700)],
  ["askChallenge", "post", "*/challenge", async () => api.askChallenge("2026-03-14")],
  [
    "answerChallenge",
    "put",
    "*/challenges/:id/answer",
    async () => api.answerChallenge(challengeId, { choice: "accepted", answeredAt: start.startedAt }),
  ],
  [
    "answerChallengeQuestion",
    "put",
    "*/challenges/:id/answers/:question",
    async () => api.answerChallengeQuestion(challengeId, bookId, { option: 1 }),
  ],
  ["listFinishedBooks", "get", "*/finished-books", async () => listFinishedBooks()],
  ["getBookProgress", "get", "*/books/:id/progress", async () => getBookProgress(book.id)],
  ["getStatistics", "get", "*/statistics", async () => getStatistics()],
  ["listDaysRead", "get", "*/statistics/days", async () => api.listDaysRead()],
  [
    "recordTimer",
    "put",
    "*/reading-sessions/:id/timer",
    async () => api.recordTimer(readingSessionId, [{ startedAt: start.startedAt }]),
  ],
  ["suggestWords", "get", "*/reading-sessions/:id/word-suggestions", async () => suggestWords(readingSessionId)],
  ["listUnknownWords", "get", "*/unknown-words", async () => listUnknownWords(1)],
  [
    "tellAgain",
    "put",
    "*/reading-sessions/:id/retellings/:language",
    async () => tellAgain(readingSessionId, knownLanguage("en")),
  ],
] as const;

const signedInRequests = requests.filter(([name]) => name !== "signIn" && name !== "signOut");

test("every function of the API module has a row in the table of requests", () => {
  const rows: readonly string[] = requests.map(([name]) => name);
  // A function that gives an address makes no request.
  const addresses = ["bookCoverUrl", "catalogueCoverUrl"];
  const functions = Object.entries(api).flatMap(([name, exported]) =>
    typeof exported === "function" && !addresses.includes(name) ? [name] : [],
  );
  const missing = functions.filter((name) => !rows.includes(name));

  expect(
    missing,
    "Add a row to `requests` for each function that calls the core server, so the tests of an" +
      " unanswered request, a missing sign-in and malformed data cover it.",
  ).toEqual([]);
});

test("the logic names the problem codes of the HTTP contract", () => {
  expect([...problemCodes].sort()).toEqual(Object.values(ProblemCode).sort());
});

test("the logic names the roles of the HTTP contract", () => {
  expect([...roles].sort()).toEqual(Object.values(AccountRole).sort());
});

describe("a confirmed request", () => {
  test("signIn gives the account", async () => {
    let sent: unknown;
    mockApi.use(
      getSignInMockHandler(async ({ request }) => {
        sent = await request.json();
        return account;
      }),
    );

    expect(await signIn(credentials)).toEqual({ kind: "confirmed", data: account });
    expect(sent).toEqual(credentials);
  });

  test("signOut gives no data", async () => {
    expect(await signOut()).toEqual({ kind: "confirmed", data: undefined });
  });

  test("getAccount gives the account", async () => {
    mockApi.use(getGetAccountMockHandler(account));

    expect(await getAccount()).toEqual({ kind: "confirmed", data: account });
  });

  test("SCREEN-094 getAccount gives for how many days photos are kept", async () => {
    mockApi.use(getGetAccountMockHandler({ ...account, photosKeptDays: 7 }));

    expect(await getAccount()).toEqual({ kind: "confirmed", data: { ...account, photosKeptDays: 7 } });
  });

  test("setAppLanguage sends the language, or nothing to clear it", async () => {
    const sent: unknown[] = [];
    mockApi.use(
      http.put("*/accounts/:id/app-language", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...account, appLanguage: "nl" });
      }),
    );

    const answer = await setAppLanguage(account.id, knownLanguage("nl"));
    await setAppLanguage(account.id, null);

    expect(answer).toEqual({ kind: "confirmed", data: { ...account, appLanguage: "nl" } });
    expect(sent).toEqual([{ appLanguage: "nl" }, {}]);
  });

  test("setGoals sends the goals, and setTheme the theme, or nothing to clear it", async () => {
    const sent: unknown[] = [];
    mockApi.use(
      http.put("*/account/goals", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json(account);
      }),
      http.put("*/account/theme", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ ...account, theme: "dark" });
      }),
    );

    expect(await setGoals(["comprehension"])).toEqual({ kind: "confirmed", data: account });
    expect(await setTheme("dark")).toEqual({ kind: "confirmed", data: { ...account, theme: "dark" } });
    await setTheme(null);

    expect(sent).toEqual([{ goals: ["comprehension"] }, { theme: "dark" }, {}]);
  });

  test("an account with a skill and a theme that the app does not know is confirmed", async () => {
    const later = { ...account, goals: ["spelling"], theme: "sepia" };
    mockApi.use(getGetAccountMockHandler(later));

    expect(await getAccount()).toEqual({ kind: "confirmed", data: later });
  });

  test("FAULT-001 an account without goals is a fault", async () => {
    mockApi.use(http.get("*/account", () => HttpResponse.json({ ...account, goals: undefined })));

    expect(await getAccount()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "getAccount", status: 200 }]);
  });

  test("API-003 getBookProgress gives each statistic, also one that the app has no name for", async () => {
    const statistics = [
      { key: "reading_sessions", value: 3 },
      { key: "a_later_one", value: 7 },
    ];
    mockApi.use(http.get(`*/books/${book.id}/progress`, () => HttpResponse.json({ statistics })));

    expect(await getBookProgress(book.id)).toEqual({ kind: "confirmed", data: statistics });
    expect(takeFaults()).toEqual([]);
  });

  test("API-003 listFinishedBooks gives each finished book, with a statistic that the app has no name for", async () => {
    const finished = {
      bookId: book.id,
      finishedAt: "2026-03-14T16:30:00.000Z",
      statistics: [{ key: "a_later_one", value: 7 }],
    };
    mockApi.use(http.get("*/finished-books", () => HttpResponse.json({ finishedBooks: [finished] })));

    expect(await listFinishedBooks()).toEqual({ kind: "confirmed", data: [finished] });
    expect(takeFaults()).toEqual([]);
  });

  test("FAULT-001 a finished book outside the contract is a fault", async () => {
    mockApi.use(http.get("*/finished-books", () => HttpResponse.json({ finishedBooks: [{ bookId: book.id }] })));

    expect(await listFinishedBooks()).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "listFinishedBooks" }]);
  });

  test("listBookmarks gives the bookmarks, and tellAgain the retelling", async () => {
    const bookmark = {
      bookId: book.id,
      readingSessionId,
      startedAt: "2026-03-14T16:00:00Z",
      stoppedAt: "2026-03-14T16:20:00Z",
      lastPage: 41,
      wordsRead: 900,
      hasStory: true,
      score: { unit: "stars" as const, amount: 4 },
      openQuestions: false,
    };
    mockApi.use(
      http.get("*/bookmarks", () => HttpResponse.json({ bookmarks: [bookmark] })),
      http.put("*/reading-sessions/:id/retellings/:language", () => HttpResponse.json({ language: "en", text: "A fox." })),
    );

    expect(await listBookmarks()).toEqual({ kind: "confirmed", data: [bookmark] });
    expect(await tellAgain(readingSessionId, knownLanguage("en"))).toEqual({
      kind: "confirmed",
      data: { language: "en", text: "A fox." },
    });
  });

  test("listUnfinishedReadingSessions gives the reading sessions, and discardReadingSession no data", async () => {
    const unfinished = { id: readingSessionId, bookId, state: "reading", startedAt: "2026-03-14T16:00:00Z" };
    mockApi.use(
      http.get("*/reading-sessions", () => HttpResponse.json({ readingSessions: [unfinished] })),
      http.delete("*/reading-sessions/:id", () => new HttpResponse(null, { status: 204 })),
    );

    expect(await listUnfinishedReadingSessions()).toEqual({ kind: "confirmed", data: [unfinished] });
    expect(await discardReadingSession(readingSessionId)).toEqual({ kind: "confirmed", data: undefined });
  });

  test("listBooks gives the books", async () => {
    mockApi.use(getListBooksMockHandler({ books: [book] }));

    expect(await listBooks()).toEqual({ kind: "confirmed", data: [book] });
  });

  test("addBook gives the book", async () => {
    let sent: unknown;
    mockApi.use(
      getAddBookMockHandler(async ({ request }) => {
        sent = await request.json();
        return book;
      }),
    );

    const answer = await addBook({ title: book.title, language: knownLanguage("en"), pageCount: 48 });

    expect(answer).toEqual({ kind: "confirmed", data: book });
    expect(sent).toEqual({ title: book.title, language: "en", pageCount: 48 });
  });

  test("searchBooks sends the text and gives the candidates", async () => {
    let sent: unknown;
    mockApi.use(
      getSearchBooksMockHandler(async ({ request }) => {
        sent = await request.json();
        return { candidates: [candidate], more: false };
      }),
    );

    expect(await searchBooks({ text: "The Fox and the Crow", page: 1 })).toEqual({ kind: "confirmed", data: { candidates: [candidate], more: false } });
    expect(sent).toEqual({ text: "The Fox and the Crow", page: 1 });
  });

  test("searchBooks sends the language, the author and the page, and gives whether a next page exists", async () => {
    let sent: unknown;
    mockApi.use(
      getSearchBooksMockHandler(async ({ request }) => {
        sent = await request.json();
        return { candidates: [candidate], more: true };
      }),
    );

    expect(await searchBooks({ text: "fox", language: knownLanguage("nl"), author: "Aesop", page: 2 })).toEqual({
      kind: "confirmed",
      data: { candidates: [candidate], more: true },
    });
    expect(sent).toEqual({ text: "fox", language: "nl", author: "Aesop", page: 2 });
  });

  test("recognisePhoto sends the photo in base64 with its media type and gives the recognition", async () => {
    let sent: unknown;
    mockApi.use(
      getRecogniseBookPhotoMockHandler(async ({ request }) => {
        sent = await request.json();
        return { title: "A Tale of 2 Owls", author: "Anna Tale", isbn: "9780306406157", language: "en" };
      }),
    );

    const answer = await recognisePhoto({ bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" });

    expect(answer).toEqual({
      kind: "confirmed",
      data: { title: "A Tale of 2 Owls", author: "Anna Tale", isbn: "9780306406157", language: knownLanguage("en") },
    });
    expect(sent).toEqual({ photo: "/9j/", mediaType: "image/jpeg" });
  });

  test("recogniseText sends the text and gives the recognition, whose missing parts are missing", async () => {
    let sent: unknown;
    mockApi.use(
      getRecogniseTextMockHandler(async ({ request }) => {
        sent = await request.json();
        return { title: "The Fox and the Crow" };
      }),
    );

    expect(await recogniseText("The Fox and the Crow by Aesop")).toEqual({
      kind: "confirmed",
      data: { title: "The Fox and the Crow" },
    });
    expect(sent).toEqual({ text: "The Fox and the Crow by Aesop" });
  });

  test("a recognition of an ISBN alone is confirmed", async () => {
    mockApi.use(getRecogniseTextMockHandler({ isbn: "9780306406157" }));

    expect(await recogniseText("x")).toEqual({ kind: "confirmed", data: { isbn: "9780306406157" } });
  });

  test.each([
    ["a title that is no string", { title: 5 }],
    ["an author that is no string", { title: "x", author: 5 }],
    ["a language that is no code of ISO 639-1", { title: "x", language: "xx" }],
    ["neither a title nor an ISBN", { author: "Aesop" }],
  ])("a recognition with %s is a fault", async (_name, data) => {
    mockApi.use(
      http.post("*/text-recognitions", () => HttpResponse.json(data)),
      http.post("*/books/photo-recognitions", () => HttpResponse.json(data)),
    );

    expect(await recogniseText("x")).toEqual({ kind: "failed" });
    expect(await recognisePhoto({ bytes: new Uint8Array([1]), mediaType: "image/png" })).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([
      { kind: "outsideContract", operation: "recogniseText", status: 200 },
      { kind: "outsideContract", operation: "recognisePhoto", status: 200 },
    ]);
  });

  test.each([
    ["has no `more`", { candidates: [candidate] }],
    ["has an author that is no string", { candidates: [{ ...candidate, authors: [1] }], more: false }],
  ])("searchBooks is a fault when the answer %s", async (_name, data) => {
    mockApi.use(http.post("*/book-searches", () => HttpResponse.json(data)));

    expect(await searchBooks({ text: "fox", page: 1 })).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "searchBooks", status: 200 }]);
  });

  test("addBook sends the author and the cover of a candidate", async () => {
    let sent: unknown;
    mockApi.use(
      getAddBookMockHandler(async ({ request }) => {
        sent = await request.json();
        return { ...book, author: "Aesop", hasCover: true };
      }),
    );

    const added = { title: book.title, language: "en", author: "Aesop", coverId: "8461797" };

    expect(await addBook(added)).toMatchObject({ kind: "confirmed", data: { author: "Aesop", hasCover: true } });
    expect(sent).toEqual(added);
  });

  test("getBookCover gives the picture, and the code of a book without one", async () => {
    mockApi.use(
      http.get("*/books/:id/cover", () => new HttpResponse("a cover", { headers: { "Content-Type": "image/jpeg" } }), { once: true }),
    );
    const answer = await getBookCover(bookId);
    expect(answer.kind === "confirmed" ? await answer.data.text() : answer).toBe("a cover");

    mockApi.use(http.get("*/books/:id/cover", () => HttpResponse.json({ code: "book_cover_unknown" }, { status: 404 })));
    expect(await getBookCover(bookId)).toEqual({ kind: "rejected", code: "book_cover_unknown" });
  });

  test("the address of the cover of a book and of a candidate is that of the HTTP contract", () => {
    expect(bookCoverUrl(bookId)).toBe(`/api/books/${bookId}/cover`);
    expect(catalogueCoverUrl("8461797")).toBe("/api/catalogue-covers/8461797");
  });

  test("startReadingSession sends the identifier and the start", async () => {
    let sent: unknown;
    mockApi.use(
      getStartReadingSessionMockHandler(async ({ request, params }) => {
        sent = { id: params.readingSessionId, body: await request.json() };
        return reading;
      }),
    );

    const answer = await startReadingSession(readingSessionId, start);

    expect(answer).toEqual({ kind: "confirmed", data: reading });
    expect(sent).toEqual({ id: readingSessionId, body: { ...start, startedAt: sentStart } });
  });

  test("SES-015 the start is sent as the time of the device with its offset", async () => {
    let sent: unknown;
    mockApi.use(
      getStartReadingSessionMockHandler(async ({ request }) => {
        sent = await request.json();
        return reading;
      }),
    );
    vi.spyOn(Date.prototype, "getTimezoneOffset").mockReturnValue(300);

    await startReadingSession(readingSessionId, start);

    expect(sent).toEqual({ ...start, startedAt: "2026-03-14T11:00:00.000-05:00" });
  });

  test("getBalance gives the points of the account", async () => {
    mockApi.use(http.get("*/balance", () => HttpResponse.json({ points: 240 })));

    expect(await getBalance()).toEqual({ kind: "confirmed", data: { points: 240 } });
  });

  test("getBalance gives the streak with the points", async () => {
    const balance = { points: 240, streak: { days: 4, lastDay: "2026-03-14" } };
    mockApi.use(http.get("*/balance", () => HttpResponse.json(balance)));

    expect(await getBalance()).toEqual({ kind: "confirmed", data: balance });
  });

  test("getBalance takes a streak outside the contract as a failure", async () => {
    mockApi.use(http.get("*/balance", () => HttpResponse.json({ points: 240, streak: { days: 0, lastDay: "2026-03-14" } })));
    takeFaults();

    expect(await getBalance()).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "getBalance" }]);
  });

  test("getBalance takes an answer outside the contract as a failure", async () => {
    mockApi.use(http.get("*/balance", () => HttpResponse.json({ points: -1 })));
    takeFaults();

    expect(await getBalance()).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "getBalance" }]);
  });

  const sessionStatistics = {
    bookId,
    day: "2026-03-14",
    language: "en",
    startsBook: true,
    statistics: [{ key: "reading_minutes", value: 20 }],
  };

  test("getStatisticsOfReader gives the titles by the identifier of each book, and none without them", async () => {
    mockApi.use(
      http.get("*/accounts/:id/statistics", () =>
        HttpResponse.json({ readingSessions: [], bookTitles: [{ bookId, title: "The Fox and the Crow" }] }),
      ),
    );
    expect(await getStatisticsOfReader(account.id)).toEqual({
      kind: "confirmed",
      data: { sessions: [], titles: new Map([[bookId, "The Fox and the Crow"]]) },
    });

    mockApi.use(http.get("*/accounts/:id/statistics", () => HttpResponse.json({ readingSessions: [] })));
    expect(await getStatisticsOfReader(account.id)).toEqual({
      kind: "confirmed",
      data: { sessions: [], titles: new Map() },
    });
  });

  test("getReadingSessionOfReader takes an answer without its book or day, or with no code of ISO 639-1, as a failure", async () => {
    const answer = {
      id: bookId,
      bookId,
      state: "completed",
      startedAt: "2026-03-14T10:00:00.000Z",
      book,
      day: "2026-03-14",
    };
    const outside = [
      { ...answer, book: undefined },
      { ...answer, day: undefined },
      { ...answer, book: { ...book, language: "xx" } },
    ];

    for (const body of outside) {
      mockApi.use(http.get("*/accounts/:id/reading-sessions/:readingSessionId", () => HttpResponse.json(body)));
      expect(await getReadingSessionOfReader(account.id, bookId)).toEqual({ kind: "failed" });
      expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "getReadingSessionOfReader" }]);
    }
  });

  test("getReadingOfReader takes a language of a book that is no code of ISO 639-1 as a failure", async () => {
    mockApi.use(
      http.get("*/accounts/:id/reading", () =>
        HttpResponse.json({ days: [], bookReadLast: { book: { ...book, language: "xx" }, finished: false } }),
      ),
    );

    expect(await getReadingOfReader(account.id)).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "getReadingOfReader" }]);
  });

  test("listReadingSessionsOfReader asks for the page and the book that it is given", async () => {
    const asked: string[] = [];
    mockApi.use(
      http.get("*/accounts/:id/reading-sessions", ({ request }) => {
        asked.push(new URL(request.url).search);
        return HttpResponse.json({ readingSessions: [], more: false });
      }),
    );

    await listReadingSessionsOfReader(account.id, 1);
    expect(await listReadingSessionsOfReader(account.id, 2, book.id)).toEqual({
      kind: "confirmed",
      data: { readingSessions: [], more: false },
    });
    expect(asked).toEqual(["?page=1", `?page=2&book=${book.id}`]);
  });

  test.each([
    [
      "listReadingSessionsOfReader",
      "*/accounts/:id/reading-sessions",
      {
        readingSessions: [
          {
            id: book.id,
            book: { ...book, language: "xx" },
            day: "2026-03-14",
            startedAt: "2026-03-14T10:00:00Z",
            handedIn: true,
            statistics: [],
          },
        ],
        more: false,
      },
      async () => listReadingSessionsOfReader(account.id, 1),
    ],
    [
      "listBooksOfReader",
      "*/accounts/:id/books",
      { books: [{ book: { ...book, language: "xx" }, statistics: [], figures: [], usualFigures: [] }] },
      async () => listBooksOfReader(account.id),
    ],
  ] as const)("%s takes a language of a book that is no code of ISO 639-1 as a failure", async (name, path, body, send) => {
    mockApi.use(http.get(path, () => HttpResponse.json(body)));

    expect(await send()).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: name }]);
  });

  test("getStatistics gives the statistics of each reading session", async () => {
    mockApi.use(http.get("*/statistics", () => HttpResponse.json({ readingSessions: [sessionStatistics] })));

    expect(await getStatistics()).toEqual({ kind: "confirmed", data: [sessionStatistics] });
  });

  test("API-003 getStatistics takes a statistic that the app does not know", async () => {
    const later = { ...sessionStatistics, statistics: [{ key: "words_learned", value: 4 }] };
    mockApi.use(http.get("*/statistics", () => HttpResponse.json({ readingSessions: [later] })));

    expect(await getStatistics()).toEqual({ kind: "confirmed", data: [later] });
  });

  test("getStatistics takes a language that is no code of ISO 639-1 as a failure", async () => {
    const readingSessions = [{ ...sessionStatistics, language: "xx" }];
    mockApi.use(http.get("*/statistics", () => HttpResponse.json({ readingSessions })));
    takeFaults();

    expect(await getStatistics()).toEqual({ kind: "failed" });
    expect(takeFaults()).toMatchObject([{ kind: "outsideContract", operation: "getStatistics" }]);
  });

  test("DEVICE-016 startReadingSession sends the goals of the start", async () => {
    let sent: unknown;
    mockApi.use(
      getStartReadingSessionMockHandler(async ({ request }) => {
        sent = await request.json();
        return reading;
      }),
    );

    await startReadingSession(readingSessionId, { ...start, goals: ["vocabulary"] });

    expect(sent).toEqual({ ...start, startedAt: sentStart, goals: ["vocabulary"] });
  });

  test("stopReading sends the identifier and the stop", async () => {
    let sent: unknown;
    mockApi.use(
      getStopReadingMockHandler(async ({ request, params }) => {
        sent = { id: params.readingSessionId, body: await request.json() };
        return awaitingSummary;
      }),
    );

    const answer = await stopReading(readingSessionId, stop);

    expect(answer).toEqual({ kind: "confirmed", data: awaitingSummary });
    expect(sent).toEqual({ id: readingSessionId, body: stop });
  });

  const intervals = [
    { startedAt: "2026-03-14T16:00:00.000Z", stoppedAt: "2026-03-14T16:10:00.000Z" },
    { startedAt: "2026-03-14T16:15:00.000Z" },
  ];
  const offset = (moment: string): string => withOffset(moment, -new Date(moment).getTimezoneOffset());
  const sentIntervals = intervals.map((interval) => ({ ...interval, startedAt: offset(interval.startedAt) }));

  test("SES-017 recordTimer sends each start with the offset of the device", async () => {
    let sent: unknown;
    mockApi.use(
      http.put("*/reading-sessions/:id/timer", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: readingSessionId });
      }),
    );

    expect(await api.recordTimer(readingSessionId, intervals)).toMatchObject({ kind: "confirmed" });
    expect(sent).toEqual({ intervals: sentIntervals });
  });

  test("SES-017 both hand-ins send the intervals with the offset of each start", async () => {
    const sent: unknown[] = [];
    mockApi.use(
      http.put("*/reading-sessions/:id/:handIn", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ id: readingSessionId });
      }),
    );

    await submitSummary(readingSessionId, { ...summary, intervals });
    await completeWithoutSummary(readingSessionId, { completedAt: summary.writtenAt, intervals });

    expect(sent).toEqual([
      { ...summary, intervals: sentIntervals },
      { completedAt: summary.writtenAt, intervals: sentIntervals },
    ]);
  });

  test("STAT-012 listDaysRead gives the list of days", async () => {
    const days = [{ day: "2026-03-14", minutes: 20 }];
    mockApi.use(http.get("*/statistics/days", () => HttpResponse.json({ days })));

    expect(await api.listDaysRead()).toEqual({ kind: "confirmed", data: days });
  });

  test("submitSummary sends the identifier and the summary", async () => {
    let sent: unknown;
    mockApi.use(
      getSubmitSummaryMockHandler(async ({ request, params }) => {
        sent = { id: params.readingSessionId, body: await request.json() };
        return completed;
      }),
    );

    const answer = await submitSummary(readingSessionId, summary);

    expect(answer).toEqual({ kind: "confirmed", data: completed });
    expect(sent).toEqual({ id: readingSessionId, body: summary });
  });

  test("SCAN-021 scanPages names the photo of a retake, and none for any other photo", async () => {
    const sent: unknown[] = [];
    mockApi.use(
      http.put("*/reading-sessions/:id/scans/:scanId", async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({ pages: [{ words: 5 }] });
      }),
    );
    const photo = { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" } as const;
    const takenAt = summary.writtenAt;

    await scanPages(readingSessionId, bookId, photo, takenAt);
    await scanPages(readingSessionId, bookId, photo, takenAt, readingSessionId);

    const body = { photo: "/9j/", mediaType: "image/jpeg", takenAt };
    expect(sent).toEqual([body, { ...body, retakeOf: readingSessionId }]);
  });

  test.each([
    ["with an orientation", { number: 12, words: 5, orientation: "left" }],
    ["without one", { number: 12, words: 5 }],
  ] as const)("SCAN-056 scanPages gives a page %s as it was answered", async (_name, page) => {
    mockApi.use(http.put("*/reading-sessions/:id/scans/:scanId", () => HttpResponse.json({ pages: [page] })));

    const answer = await scanPages(
      readingSessionId,
      bookId,
      { bytes: new Uint8Array([255, 216, 255]), mediaType: "image/jpeg" },
      summary.writtenAt,
    );

    expect(answer).toStrictEqual({ kind: "confirmed", data: { pages: [page] } });
  });

  test("getReadingSession gives the reading session with its assessment", async () => {
    mockApi.use(getGetReadingSessionMockHandler(completed));

    expect(await getReadingSession(readingSessionId)).toEqual({ kind: "confirmed", data: completed });
  });

  test.each(requests)("%s understands the mock API", async (_name, _method, _path, send) => {
    expect(await send()).toHaveProperty("kind", "confirmed");
  });
});

describe("a rejected request", () => {
  test("signIn gives the code of wrong credentials", async () => {
    mockApi.use(
      http.post("*/sign-in", () => HttpResponse.json({ code: "credentials_rejected" }, { status: 401 })),
    );

    expect(await signIn(credentials)).toEqual({ kind: "rejected", code: "credentials_rejected" });
  });

  test("addBook gives the code of the refusal", async () => {
    mockApi.use(
      http.post("*/books", () => HttpResponse.json({ code: "book_title_blank" }, { status: 422 })),
    );

    expect(await addBook({ title: " ", language: knownLanguage("en") })).toEqual({
      kind: "rejected",
      code: "book_title_blank",
    });
  });

  test("searchBooks gives the code of an outage of the catalogue, which has the status of a failure", async () => {
    mockApi.use(
      http.post("*/book-searches", () =>
        HttpResponse.json({ code: "book_catalogue_unavailable" }, { status: 503 }),
      ),
    );

    expect(await searchBooks({ text: "The Fox and the Crow", page: 1 })).toEqual({
      kind: "rejected",
      code: "book_catalogue_unavailable",
    });
  });

  test("recognisePhoto and recogniseText give the code of an outage of the LLM, which has the status of a failure", async () => {
    mockApi.use(
      http.post("*/books/photo-recognitions", () =>
        HttpResponse.json({ code: "book_recognition_unavailable" }, { status: 503 }),
      ),
      http.post("*/text-recognitions", () => HttpResponse.json({ code: "book_recognition_unavailable" }, { status: 503 })),
    );

    const rejection = { kind: "rejected", code: "book_recognition_unavailable" };
    expect(await recognisePhoto({ bytes: new Uint8Array([1]), mediaType: "image/png" })).toEqual(rejection);
    expect(await recogniseText("x")).toEqual(rejection);
  });

  test.each(["book_photo_too_large", "book_photo_malformed", "book_not_recognised"])(
    "recognisePhoto gives the code %s",
    async (code) => {
      mockApi.use(http.post("*/books/photo-recognitions", () => HttpResponse.json({ code }, { status: 422 })));

      expect(await recognisePhoto({ bytes: new Uint8Array([1]), mediaType: "image/png" })).toEqual({ kind: "rejected", code });
    },
  );

  test("searchBooks gives the code of a blank search", async () => {
    mockApi.use(http.post("*/book-searches", () => HttpResponse.json({ code: "book_search_blank" }, { status: 422 })));

    expect(await searchBooks({ text: " ", page: 1 })).toEqual({ kind: "rejected", code: "book_search_blank" });
  });

  test("stopReading gives the code of a conflict", async () => {
    mockApi.use(
      http.put("*/reading-sessions/:id/stop", () =>
        HttpResponse.json({ code: "reading_session_not_reading" }, { status: 409 }),
      ),
    );

    expect(await stopReading(readingSessionId, stop)).toEqual({
      kind: "rejected",
      code: "reading_session_not_reading",
    });
  });

  test("getReadingSession gives the code of an unknown reading session", async () => {
    mockApi.use(
      http.get("*/reading-sessions/:id", () =>
        HttpResponse.json({ code: "reading_session_unknown" }, { status: 404 }),
      ),
    );

    expect(await getReadingSession(readingSessionId)).toEqual({
      kind: "rejected",
      code: "reading_session_unknown",
    });
  });
});

describe("a language that is no code of ISO 639-1", () => {
  const xx = "xx";

  test.each([
    ["getAccount", "get", "*/account", async () => getAccount(), { ...account, bookLanguages: [xx] }],
    ["listAccounts", "get", "*/accounts", async () => listAccounts(), { accounts: [{ ...account, bookLanguages: [xx] }] }],
    [
      "setBookLanguages",
      "put",
      "*/accounts/:id/book-languages",
      async () => setBookLanguages(account.id, [knownLanguage("en")]),
      { ...account, bookLanguages: [xx] },
    ],
    ["getAccount", "get", "*/account", async () => getAccount(), { ...account, appLanguage: xx }],
    ["listBooks", "get", "*/books", async () => listBooks(), { books: [{ ...book, language: xx }] }],
    [
      "addBook",
      "post",
      "*/books",
      async () => addBook({ title: book.title, language: knownLanguage("en") }),
      { ...book, language: xx },
    ],
    [
      "searchBooks",
      "post",
      "*/book-searches",
      async () => searchBooks({ text: "The Fox and the Crow", page: 1 }),
      { candidates: [{ ...candidate, language: xx }], more: false },
    ],
  ] as const)("a response of %s that holds it is a fault", async (operation, method, path, send, data) => {
    mockApi.use(http[method](path, () => HttpResponse.json(data, { status: method === "post" && path === "*/books" ? 201 : 200 })));

    expect(await send()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation, status: method === "post" && path === "*/books" ? 201 : 200 }]);
  });
});

describe("a request without a sign-in", () => {
  test.each(signedInRequests)("%s says that no account is signed in", async (_name, method, path, send) => {
    mockApi.use(http[method](path, () => HttpResponse.json({ code: "not_signed_in" }, { status: 401 })));

    expect(await send()).toEqual({ kind: "notSignedIn" });
  });
});

describe("a request that the core server does not answer within the contract", () => {
  test.each(requests)("%s is unreachable without an answer", async (_name, method, path, send) => {
    mockApi.use(http[method](path, () => HttpResponse.error()));

    expect(await send()).toEqual({ kind: "unreachable" });
  });

  test.each(requests)("%s is unreachable when the core server fails", async (_name, method, path, send) => {
    mockApi.use(http[method](path, () => new HttpResponse(null, { status: 503 })));

    expect(await send()).toEqual({ kind: "unreachable" });
  });

  test.each(requests)(
    "%s is unreachable when the answer is not JSON",
    async (_name, method, path, send) => {
      mockApi.use(http[method](path, () => HttpResponse.html("<p>Sign in to the network</p>")));

      expect(await send()).toEqual({ kind: "unreachable" });
    },
  );

  test.each(requests)("%s has failed when the core server names its fault", async (_name, method, path, send) => {
    mockApi.use(http[method](path, () => HttpResponse.json({ code: "internal_error" }, { status: 500 })));

    expect(await send()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([]);
  });

  test.each([
    ["a gateway without a core server behind it", 502],
    ["a web server that does not know the path", 404],
  ])("a write is unreachable behind %s", async (_name, status) => {
    mockApi.use(http.put("*/reading-sessions/:id/stop", () => HttpResponse.html("<h1>nginx</h1>", { status })));

    expect(await stopReading(readingSessionId, stop)).toEqual({ kind: "unreachable" });
  });

  test("FAULT-001 a write is unreachable, with a fault, behind a proxy that refuses without a code", async () => {
    mockApi.use(http.put("*/reading-sessions/:id/stop", () => HttpResponse.json({ error: "denied" }, { status: 403 })));

    expect(await stopReading(readingSessionId, stop)).toEqual({ kind: "unreachable" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "stopReading", status: 403 }]);
  });

  test.each([
    ["startReadingSession", "*/reading-sessions/:id", async () => startReadingSession(readingSessionId, start)],
    ["stopReading", "*/reading-sessions/:id/stop", async () => stopReading(readingSessionId, stop)],
    ["submitSummary", "*/reading-sessions/:id/summary", async () => submitSummary(readingSessionId, summary)],
    ["finishBook", "*/books/:id/finished", async () => finishBook(bookId, { finishedAt: summary.writtenAt })],
    [
      "scanPages",
      "*/reading-sessions/:id/scans/:scanId",
      async () =>
        scanPages(readingSessionId, bookId, { bytes: new Uint8Array([1]), mediaType: "image/jpeg" }, summary.writtenAt),
    ],
  ] as const)("FAULT-001 %s has failed when the refusal belongs to another operation", async (operation, path, send) => {
    mockApi.use(http.put(path, () => HttpResponse.json({ code: "book_title_blank" }, { status: 422 })));

    expect(await send()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation, status: 422 }]);
  });

  test.each(requests)(
    "FAULT-001 %s has failed, with a fault, when the data has another shape",
    async (operation, method, path, send) => {
      mockApi.use(http[method](path, () => HttpResponse.json({ status: "ok" })));

      expect(await send()).toEqual({ kind: "failed" });
      expect(takeFaults()).toEqual([{ kind: "outsideContract", operation, status: 200 }]);
    },
  );

  test.each(requests)(
    "FAULT-001 %s has failed, with a fault, when the refusal has no known code",
    async (operation, method, path, send) => {
      mockApi.use(http[method](path, () => HttpResponse.json({ code: "teapot" }, { status: 418 })));

      expect(await send()).toEqual({ kind: "failed" });
      expect(takeFaults()).toEqual([{ kind: "outsideContract", operation, status: 418 }]);
    },
  );

  test.each([
    ["an unknown state", { state: "paused" }],
    ["an identifier that is no UUID", { id: "one" }],
    ["a start that is no moment", { startedAt: "yesterday" }],
    ["a score above the scale", { assessment: { score: 101 } }],
    ["a stop that is no text", { stoppedAt: 5 }],
    ["a summary without its moment", { summary: { text: summary.text } }],
    ["an assessment without a score", { assessment: {} }],
  ])("getReadingSession has failed when the reading session has %s", async (_name, property) => {
    mockApi.use(http.get("*/reading-sessions/:id", () => HttpResponse.json({ ...completed, ...property })));

    expect(await getReadingSession(readingSessionId)).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "getReadingSession", status: 200 }]);
  });

  test.each([
    ["a failure of the core server", 503, []],
    [
      "a status that refuses nothing",
      201,
      [
        { kind: "outsideContract", operation: "stopReading", status: 201 },
        { kind: "outsideContract", operation: "getAccount", status: 201 },
      ],
    ],
  ])("a problem code under %s is no rejection", async (_name, status, faults) => {
    mockApi.use(
      http.put("*/reading-sessions/:id/stop", () =>
        HttpResponse.json({ code: "reading_session_not_reading" }, { status }),
      ),
      http.get("*/account", () => HttpResponse.json({ code: "not_signed_in" }, { status })),
    );

    expect(await stopReading(readingSessionId, stop)).toEqual({ kind: "failed" });
    expect(await getAccount()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual(faults);
  });

  test.each([
    ["the status of a fault", 500, []],
    ["a status that refuses", 422, [{ kind: "outsideContract", operation: "addBook", status: 422 }]],
  ])("the code of a fault under %s is no rejection", async (_name, status, faults) => {
    mockApi.use(http.post("*/books", () => HttpResponse.json({ code: "internal_error" }, { status })));

    expect(await addBook({ title: book.title, language: knownLanguage("en"), pageCount: 48 })).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual(faults);
  });

  test("another code under the status of an outage of the catalogue is no rejection", async () => {
    mockApi.use(
      http.post("*/book-searches", () => HttpResponse.json({ code: "book_search_blank" }, { status: 503 })),
      http.post("*/books", () => HttpResponse.json({ code: "book_catalogue_unavailable" }, { status: 500 })),
    );

    expect(await searchBooks({ text: "x", page: 1 })).toEqual({ kind: "failed" });
    expect(await addBook({ title: "x", language: knownLanguage("en") })).toEqual({ kind: "failed" });
  });

  test("listBooks has failed when one book has another shape", async () => {
    mockApi.use(http.get("*/books", () => HttpResponse.json({ books: [book, { id: bookId }] })));

    expect(await listBooks()).toEqual({ kind: "failed" });
    expect(takeFaults()).toEqual([{ kind: "outsideContract", operation: "listBooks", status: 200 }]);
  });
});

describe("the answer to a write of a reading session", () => {
  const writes = [
    ["startReadingSession", "*/reading-sessions/:id", async () => startReadingSession(readingSessionId, start)],
    ["stopReading", "*/reading-sessions/:id/stop", async () => stopReading(readingSessionId, stop)],
    ["submitSummary", "*/reading-sessions/:id/summary", async () => submitSummary(readingSessionId, summary)],
  ] as const;

  test.each(writes)(
    "%s is confirmed when the answer names the reading session",
    async (_name, path, send) => {
      const laterContract = { id: readingSessionId, state: "paused" };
      mockApi.use(http.put(path, () => HttpResponse.json(laterContract)));

      expect(await send()).toEqual({ kind: "confirmed", data: laterContract });
    },
  );

  test.each(writes)(
    "%s has failed, with a fault, when the answer names another reading session",
    async (operation, path, send) => {
      mockApi.use(http.put(path, () => HttpResponse.json({ ...completed, id: bookId })));

      expect(await send()).toEqual({ kind: "failed" });
      expect(takeFaults()).toEqual([{ kind: "outsideContract", operation, status: 200 }]);
    },
  );
});

test("FAULT-001 a defect during a request is a fault, and the request counts as unanswered", async () => {
  const defect = vi.spyOn(AbortSignal, "timeout").mockImplementation(() => {
    throw new RangeError("Bookworm");
  });

  const answer = await getAccount();

  defect.mockRestore();
  expect(answer).toEqual({ kind: "unreachable" });
  expect(takeFaults()).toEqual([expect.objectContaining({ kind: "uncaught", error: "RangeError" })]);
});

describe("a request that the core server does not answer in time", () => {
  // The timeout of a test passes on the next turn of the event loop.
  function passTimeoutsAtOnce(): MockInstance<typeof AbortSignal.timeout> {
    return vi.spyOn(AbortSignal, "timeout").mockImplementation(() => {
      const controller = new AbortController();
      setTimeout(() => {
        controller.abort(new DOMException("The request timed out.", "TimeoutError"));
      }, 0);
      return controller.signal;
    });
  }
  const neverAnswers = async (): Promise<never> => new Promise(() => undefined);

  // The core server may take ten seconds to ask the catalogue, 20 to have a photo read, 8 to have a text read
  // and 50 to have the pages on a photo read, with two rounds of 8 for its page breaks.
  const timeouts: Readonly<Record<string, number>> = {
    scanPages: 70_000,
    // Without the photo, the page breaks around it are checked too.
    removeScan: 26_000,
    searchBooks: 15_000,
    addBook: 15_000,
    recognisePhoto: 25_000,
    recogniseText: 12_000,
    // The core server may take 45 seconds to have a retelling written.
    tellAgain: 50_000,
    // The core server may take 15 seconds to have the hard words of a passage named.
    suggestWords: 20_000,
  };

  test.each(requests)("%s is unreachable after its time", async (name, method, path, send) => {
    const timeout = passTimeoutsAtOnce();
    mockApi.use(http[method](path, neverAnswers));

    expect(await send()).toEqual({ kind: "unreachable" });
    expect(timeout).toHaveBeenCalledWith(timeouts[name] ?? 10_000);
  });
});
