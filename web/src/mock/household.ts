// A mock household with a memory, for a walk through the app: it holds one
// sign-in, the books that were added and the reading sessions that were
// written, as the core server does for one browser. It keeps them in the
// storage it is given, so a page that is loaded again finds them. A reading
// session goes through its states in the order of the core server. The
// household checks no password and no bounds.
import { http, HttpResponse, type PathParams, type RequestHandler } from "msw";

import type {
  Account,
  Book,
  Credentials,
  NewBook,
  NewSummary,
  ProblemCode,
  ReadingSession,
  ReadingStart,
  ReadingStop,
} from "../api/generated/client.schemas";

interface ReadingSessionPath {
  readonly readingSessionId: string;
}

interface Recorded {
  /** The account that started the reading session. */
  readonly accountId: string;
  readonly readingSession: ReadingSession;
  /** Whether the app has asked for the reading session since it was completed. */
  readonly askedSinceCompleted: boolean;
}

interface Household {
  /** The account that is signed in, or null. */
  readonly account: Account | null;
  readonly books: readonly Book[];
  readonly recorded: readonly Recorded[];
}

/** Where the household keeps its state: the session storage of the tab. */
export type HouseholdStorage = Pick<Storage, "getItem" | "setItem">;

const STORAGE_KEY = "dogear.mock.household";
const EMPTY: Household = { account: null, books: [], recorded: [] };

/** The score of every summary, as the fixed LLM provider of a local assessment worker gives it. */
const SCORE = 70;

// The household alone writes the stored text, so the outline is all it checks.
function isHousehold(value: unknown): value is Household {
  return (
    typeof value === "object" &&
    value !== null &&
    "account" in value &&
    "books" in value &&
    Array.isArray(value.books) &&
    "recorded" in value &&
    Array.isArray(value.recorded)
  );
}

function parse(text: string): Household {
  try {
    const value: unknown = JSON.parse(text);
    return isHousehold(value) ? value : EMPTY;
  } catch (error) {
    if (!(error instanceof SyntaxError)) {
      throw error;
    }
    return EMPTY;
  }
}

function hash(text: string, seed: number): string {
  let value = seed;
  for (const character of text) {
    value = Math.imul(value ^ (character.codePointAt(0) ?? 0), 0x01000193) >>> 0;
  }
  return value.toString(16).padStart(8, "0");
}

/** An identifier in the form of a UUID that is the same for the same name. */
function accountIdOf(name: string): string {
  return `${hash(name, 0x811c9dc5)}-0000-4000-a000-0000${hash(name, 0x9747b28c)}`;
}

function bookId(nth: number): string {
  return `00000000-0000-4000-b000-${String(nth).padStart(12, "0")}`;
}

function problem(code: ProblemCode, status: number): Response {
  return HttpResponse.json({ code }, { status });
}

function isSameMoment(one: string, other: string | undefined): boolean {
  return other !== undefined && Date.parse(one) === Date.parse(other);
}

/** What a write makes of a recorded reading session: its next state, or the code of a rejection. */
type Step = (readingSession: ReadingSession) => ReadingSession | ProblemCode;

function stopAt(stoppedAt: string): Step {
  return (readingSession) => {
    if (readingSession.state === "reading") {
      return { ...readingSession, state: "awaiting_summary", stoppedAt };
    }
    return isSameMoment(stoppedAt, readingSession.stoppedAt) ? readingSession : "reading_session_not_reading";
  };
}

function summarize(summary: NewSummary): Step {
  return (readingSession) => {
    if (readingSession.state === "awaiting_summary") {
      return { ...readingSession, state: "completed", summary };
    }
    const isRepeat =
      readingSession.summary?.text === summary.text &&
      isSameMoment(summary.writtenAt, readingSession.summary.writtenAt);
    return isRepeat ? readingSession : "reading_session_not_awaiting_summary";
  };
}

function startWith(start: ReadingStart): Step {
  return (readingSession) =>
    readingSession.bookId === start.bookId && isSameMoment(start.startedAt, readingSession.startedAt)
      ? readingSession
      : "reading_session_conflict";
}

export function mockHouseholdHandlers(storage: HouseholdStorage): RequestHandler[] {
  function household(): Household {
    return parse(storage.getItem(STORAGE_KEY) ?? "");
  }

  function keep(next: Household): void {
    storage.setItem(STORAGE_KEY, JSON.stringify(next));
  }

  function record(next: Recorded): void {
    const { recorded, ...rest } = household();
    const others = recorded.filter((other) => other.readingSession.id !== next.readingSession.id);
    keep({ ...rest, recorded: [...others, next] });
  }

  /** Answer for the account that is signed in. */
  function signedIn(answer: (account: Account) => Response): Response {
    const { account } = household();
    return account === null ? problem("not_signed_in", 401) : answer(account);
  }

  /** Take a reading session of the account that is signed in a step further, and answer with its state. */
  function step(id: string, next: Step, asked = false): Response {
    return signedIn((account) => {
      const found = household().recorded.find(
        (other) => other.readingSession.id === id && other.accountId === account.id,
      );
      if (found === undefined) {
        return problem("reading_session_unknown", 404);
      }
      const readingSession = next(found.readingSession);
      if (typeof readingSession === "string") {
        return problem(readingSession, 409);
      }
      const isAskedNow = asked && readingSession.state === "completed";
      record({ ...found, readingSession, askedSinceCompleted: found.askedSinceCompleted || isAskedNow });
      return HttpResponse.json(readingSession);
    });
  }

  return [
    http.post<PathParams, Credentials>("*/sign-in", async ({ request }) => {
      const { name } = await request.json();
      const account: Account = { id: accountIdOf(name), name, role: "reader" };
      keep({ ...household(), account });
      return HttpResponse.json(account);
    }),
    http.post("*/sign-out", () => {
      keep({ ...household(), account: null });
      return new HttpResponse(null, { status: 204 });
    }),
    http.get("*/account", () => signedIn((account) => HttpResponse.json(account))),
    http.get("*/books", () => signedIn(() => HttpResponse.json({ books: household().books }))),
    http.post<PathParams, NewBook>("*/books", async ({ request }) => {
      const added = await request.json();
      return signedIn(() => {
        const { books, ...rest } = household();
        const book = { ...added, id: bookId(books.length + 1) };
        keep({ ...rest, books: [...books, book] });
        return HttpResponse.json(book, { status: 201 });
      });
    }),
    http.put<ReadingSessionPath, ReadingStart>(
      "*/reading-sessions/:readingSessionId",
      async ({ params, request }) => {
        const id = params.readingSessionId;
        const start = await request.json();
        return signedIn((account) => {
          const isRecorded = household().recorded.some((other) => other.readingSession.id === id);
          if (isRecorded) {
            // A reading session of another account is unknown to this one, and its identifier is taken.
            const answer = step(id, startWith(start));
            return answer.status === 404 ? problem("reading_session_conflict", 409) : answer;
          }
          const readingSession: ReadingSession = { ...start, id, state: "reading" };
          record({ accountId: account.id, readingSession, askedSinceCompleted: false });
          return HttpResponse.json(readingSession);
        });
      },
    ),
    http.put<ReadingSessionPath, ReadingStop>(
      "*/reading-sessions/:readingSessionId/stop",
      async ({ params, request }) => {
        const { stoppedAt } = await request.json();
        return step(params.readingSessionId, stopAt(stoppedAt));
      },
    ),
    http.put<ReadingSessionPath, NewSummary>(
      "*/reading-sessions/:readingSessionId/summary",
      async ({ params, request }) => step(params.readingSessionId, summarize(await request.json())),
    ),
    // The assessment worker answers a moment after the summary: the first
    // request for a completed reading session finds no assessment, the next does.
    http.get<ReadingSessionPath>("*/reading-sessions/:readingSessionId", ({ params }) => {
      const id = params.readingSessionId;
      const isAssessed = household().recorded.some(
        (other) => other.readingSession.id === id && other.askedSinceCompleted,
      );
      return step(
        id,
        (readingSession) => (isAssessed ? { ...readingSession, assessment: { score: SCORE } } : readingSession),
        true,
      );
    }),
  ];
}
