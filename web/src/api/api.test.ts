import { http, HttpResponse } from "msw";
import { describe, expect, test, vi, type MockInstance } from "vitest";

import { problemCodes, roles } from "../logic/ports";
import { mockApi } from "../test/setup";
import {
  getAddBookMockHandler,
  getGetAccountMockHandler,
  getGetReadingSessionMockHandler,
  getListBooksMockHandler,
  getSignInMockHandler,
  getStartReadingSessionMockHandler,
  getStopReadingMockHandler,
  getSubmitSummaryMockHandler,
} from "./generated/client.msw";
import { AccountRole, ProblemCode } from "./generated/client.schemas";
import * as api from ".";
import {
  addBook,
  getAccount,
  getReadingSession,
  isServerHealthy,
  listBooks,
  signIn,
  signOut,
  startReadingSession,
  stopReading,
  submitSummary,
} from ".";

const readingSessionId = "00000000-0000-4000-8000-000000000001";
const bookId = "00000000-0000-4000-8000-00000000000b";
const account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader" } as const;
const book = { id: bookId, title: "The Fox and the Crow", language: "en", pageCount: 48 };
const credentials = { name: "bookworm", password: "correct horse battery staple" };
const start = { bookId, startedAt: "2026-03-14T16:00:00.000Z" };
const stop = { stoppedAt: "2026-03-14T16:20:00.000Z" };
const summary = { text: "A fox outwits a crow.", writtenAt: "2026-03-14T16:25:00.000Z" };
const reading = { id: readingSessionId, state: "reading", ...start } as const;
const awaitingSummary = { ...reading, ...stop, state: "awaiting_summary" } as const;
const completed = { ...awaitingSummary, state: "completed", summary, assessment: { score: 70 } } as const;

const requests = [
  ["signIn", "post", "*/sign-in", () => signIn(credentials)],
  ["signOut", "post", "*/sign-out", () => signOut()],
  ["getAccount", "get", "*/account", () => getAccount()],
  ["listBooks", "get", "*/books", () => listBooks()],
  ["addBook", "post", "*/books", () => addBook({ title: book.title, language: book.language })],
  [
    "startReadingSession",
    "put",
    "*/reading-sessions/:id",
    () => startReadingSession(readingSessionId, start),
  ],
  ["stopReading", "put", "*/reading-sessions/:id/stop", () => stopReading(readingSessionId, stop)],
  [
    "submitSummary",
    "put",
    "*/reading-sessions/:id/summary",
    () => submitSummary(readingSessionId, summary),
  ],
  ["getReadingSession", "get", "*/reading-sessions/:id", () => getReadingSession(readingSessionId)],
] as const;

const signedInRequests = requests.filter(([name]) => name !== "signIn" && name !== "signOut");

// The health check gives a boolean and no answer, so it has tests of its own.
const requestsWithoutAnAnswer = ["isServerHealthy"];

test("every function of the API module has a row in the table of requests", () => {
  const rows: readonly string[] = [...requests.map(([name]) => name), ...requestsWithoutAnAnswer];
  const functions = Object.entries(api).flatMap(([name, exported]) =>
    typeof exported === "function" ? [name] : [],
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

    const answer = await addBook({ title: book.title, language: "en", pageCount: 48 });

    expect(answer).toEqual({ kind: "confirmed", data: book });
    expect(sent).toEqual({ title: book.title, language: "en", pageCount: 48 });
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
    expect(sent).toEqual({ id: readingSessionId, body: start });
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

    expect(await addBook({ title: " ", language: "en" })).toEqual({
      kind: "rejected",
      code: "book_title_blank",
    });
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

  test.each(requests)(
    "%s is unreachable when the data has another shape",
    async (_name, method, path, send) => {
      mockApi.use(http[method](path, () => HttpResponse.json({ status: "ok" })));

      expect(await send()).toEqual({ kind: "unreachable" });
    },
  );

  test.each(requests)(
    "%s is unreachable when the refusal has no known code",
    async (_name, method, path, send) => {
      mockApi.use(http[method](path, () => HttpResponse.json({ code: "teapot" }, { status: 418 })));

      expect(await send()).toEqual({ kind: "unreachable" });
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
  ])("getReadingSession is unreachable when the reading session has %s", async (_name, property) => {
    mockApi.use(http.get("*/reading-sessions/:id", () => HttpResponse.json({ ...completed, ...property })));

    expect(await getReadingSession(readingSessionId)).toEqual({ kind: "unreachable" });
  });

  test.each([
    ["a failure of the core server", 503],
    ["a status that refuses nothing", 201],
  ])("a problem code under %s is no rejection", async (_name, status) => {
    mockApi.use(
      http.put("*/reading-sessions/:id/stop", () =>
        HttpResponse.json({ code: "reading_session_not_reading" }, { status }),
      ),
      http.get("*/account", () => HttpResponse.json({ code: "not_signed_in" }, { status })),
    );

    expect(await stopReading(readingSessionId, stop)).toEqual({ kind: "unreachable" });
    expect(await getAccount()).toEqual({ kind: "unreachable" });
  });

  test("listBooks is unreachable when one book has another shape", async () => {
    mockApi.use(http.get("*/books", () => HttpResponse.json({ books: [book, { id: bookId }] })));

    expect(await listBooks()).toEqual({ kind: "unreachable" });
  });
});

describe("the answer to a write of a reading session", () => {
  const writes = [
    ["startReadingSession", "*/reading-sessions/:id", () => startReadingSession(readingSessionId, start)],
    ["stopReading", "*/reading-sessions/:id/stop", () => stopReading(readingSessionId, stop)],
    ["submitSummary", "*/reading-sessions/:id/summary", () => submitSummary(readingSessionId, summary)],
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
    "%s is unreachable when the answer names another reading session",
    async (_name, path, send) => {
      mockApi.use(http.put(path, () => HttpResponse.json({ ...completed, id: bookId })));

      expect(await send()).toEqual({ kind: "unreachable" });
    },
  );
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
  const neverAnswers = (): Promise<never> => new Promise(() => undefined);

  test.each(requests)("%s is unreachable after ten seconds", async (_name, method, path, send) => {
    const timeout = passTimeoutsAtOnce();
    mockApi.use(http[method](path, neverAnswers));

    expect(await send()).toEqual({ kind: "unreachable" });
    expect(timeout).toHaveBeenCalledWith(10_000);
  });

  test("the core server is not healthy after ten seconds", async () => {
    const timeout = passTimeoutsAtOnce();
    mockApi.use(http.get("*/health", neverAnswers));

    expect(await isServerHealthy()).toBe(false);
    expect(timeout).toHaveBeenCalledWith(10_000);
  });
});
