// A mock household with a memory, for a walk through the app: the core server
// of src/mock/core-server.ts behind the HTTP contract. It keeps the household
// in the storage it is given, so a page that is loaded again finds it. Any
// name signs in, with any password. The name "parent" signs in as a parent,
// any other name as a reader.
import { http, HttpResponse, type JsonBodyType, type PathParams, type RequestHandler } from "msw";

import type {
  BookLanguages,
  Answer,
  AssessmentRequest,
  StatedReadingTime,
  Completion,
  TierSettings,
  Goals,
  ThemeChoice,
  ThemePurchase,
  AppLanguage,
  BookFinished,
  BookPhoto,
  BookSearch,
  ChallengeAnswer,
  ChallengeDay,
  Credentials,
  NewBook,
  NewSummary,
  PagePhoto,
  ProblemCode,
  ReadingStart,
  ReadingStop,
  RecognitionText,
  Timer,
} from "../api/generated/client.schemas";
import type { Account, Book } from "../logic/ports";
import { createCoreServer, EMPTY_HOUSEHOLD, type Household, type Outcome } from "./core-server";

interface AccountPath {
  readonly accountId: string;
}

interface BookPath {
  readonly bookId: string;
}

interface CoverPath {
  readonly coverId: string;
}

interface ReadingSessionPath {
  readonly readingSessionId: string;
}

interface ChallengePath {
  readonly challengeId: string;
}

interface ScanPath extends ReadingSessionPath {
  readonly scanId: string;
}

/** Where the household keeps its state: the session storage of the tab. */
export type HouseholdStorage = Pick<Storage, "getItem" | "setItem">;

const STORAGE_KEY = "dogear.mock.household";

// The household alone writes the stored text, so the outline is all it checks.
function isHousehold(value: unknown): value is Household {
  return (
    typeof value === "object" &&
    value !== null &&
    "signedIn" in value &&
    "books" in value &&
    Array.isArray(value.books) &&
    "readingSessions" in value &&
    Array.isArray(value.readingSessions)
  );
}

// A household that an earlier session stored has books without a cover property, no accounts and no discarded
// reading sessions.
function completed(household: Household): Household {
  const stored: readonly (Omit<Book, "hasCover"> & { readonly hasCover?: boolean })[] = household.books;
  const earlier: { readonly accounts?: readonly Account[]; readonly discarded?: readonly string[] } = household;
  // An account that an earlier session stored has no tier and no goals.
  type Earlier = Omit<Account, "tier" | "goals"> & Partial<Pick<Account, "tier" | "goals">>;
  const whole = (account: Earlier): Account => ({
    ...account,
    tier: account.tier ?? "navigator",
    goals: account.goals ?? [],
  });
  const accounts: readonly Earlier[] = earlier.accounts ?? (household.signedIn === null ? [] : [household.signedIn]);
  return {
    ...household,
    signedIn: household.signedIn === null ? null : whole(household.signedIn),
    discarded: earlier.discarded ?? [],
    accounts: accounts.map(whole),
    books: stored.map((book) => ({ ...book, hasCover: book.hasCover ?? false })),
  };
}

function parse(text: string): Household {
  try {
    const value: unknown = JSON.parse(text);
    return isHousehold(value) ? completed(value) : EMPTY_HOUSEHOLD;
  } catch (error) {
    if (!(error instanceof SyntaxError)) {
      throw error;
    }
    return EMPTY_HOUSEHOLD;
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

// The status of each code, as server/api/src/dogear_api/services/problems.py
// gives it. A code that is absent here is a refusal of the content.
const STATUS: Partial<Readonly<Record<ProblemCode, number>>> = {
  not_signed_in: 401,
  not_a_parent: 403,
  account_not_found: 404,
  credentials_rejected: 401,
  book_cover_unknown: 404,
  book_read_too_much: 409,
  book_catalogue_unavailable: 503,
  book_recognition_unavailable: 503,
  reading_session_unknown: 404,
  reading_session_conflict: 409,
  reading_session_discarded: 409,
  reading_session_completed: 409,
  reading_session_not_reading: 409,
  reading_session_not_awaiting_summary: 409,
  reading_session_not_stopped: 409,
  scan_conflict: 409,
  page_reading_unavailable: 503,
  reading_session_not_completed: 409,
  retelling_unavailable: 503,
  question_unknown: 404,
  question_answered: 409,
  reading_time_too_long: 422,
  challenge_unknown: 404,
  challenge_answered: 409,
  challenge_replaced: 409,
  theme_owned: 409,
  theme_not_for_sale: 409,
  balance_too_low: 409,
  theme_not_owned: 409,
};

function respondWithCover(outcome: Outcome<Uint8Array>): Response {
  return outcome.kind === "confirmed"
    ? new HttpResponse(outcome.data, { headers: { "Content-Type": "image/jpeg" } })
    : respond(outcome);
}

function respond<Data extends JsonBodyType>(outcome: Outcome<Data>, status = 200): Response {
  return outcome.kind === "confirmed"
    ? HttpResponse.json(outcome.data, { status })
    : HttpResponse.json({ code: outcome.code }, { status: STATUS[outcome.code] ?? 422 });
}

export function mockHouseholdHandlers(storage: HouseholdStorage): RequestHandler[] {
  const server = createCoreServer(
    {
      read: () => parse(storage.getItem(STORAGE_KEY) ?? ""),
      write: (household) => {
        storage.setItem(STORAGE_KEY, JSON.stringify(household));
      },
    },
    {
      accountOf: ({ name }): Account => ({
        id: accountIdOf(name),
        name,
        role: name.toLowerCase() === "parent" ? "parent" : "reader",
        bookLanguages: [],
        tier: "navigator",
        goals: [],
      }),
      // So that a person who tries the app sees a photo to take again.
      isCutOff: (nth) => nth === 2,
    },
  );

  return [
    http.post<PathParams, Credentials>("*/sign-in", async ({ request }) =>
      respond(server.signIn(await request.json())),
    ),
    http.post("*/sign-out", () => {
      server.signOut();
      return new HttpResponse(null, { status: 204 });
    }),
    http.get("*/account", () => respond(server.getAccount(server.signedIn()))),
    http.get("*/accounts", () => {
      const listed = server.listAccounts(server.signedIn());
      return respond(listed.kind === "confirmed" ? { ...listed, data: { accounts: listed.data } } : listed);
    }),
    http.put<AccountPath, BookLanguages>("*/accounts/:accountId/book-languages", async ({ params, request }) =>
      respond(server.setBookLanguages(server.signedIn(), params.accountId, await request.json())),
    ),
    http.put<AccountPath, AppLanguage>("*/accounts/:accountId/app-language", async ({ params, request }) =>
      respond(server.setAppLanguage(server.signedIn(), params.accountId, await request.json())),
    ),
    http.put<PathParams, Goals>("*/account/goals", async ({ request }) =>
      respond(server.setGoals(server.signedIn(), await request.json())),
    ),
    http.put<PathParams, ThemeChoice>("*/account/theme", async ({ request }) =>
      respond(server.setTheme(server.signedIn(), await request.json())),
    ),
    http.get("*/account/themes", () => respond(server.listThemes(server.signedIn()))),
    http.post<PathParams, ThemePurchase>("*/account/themes", async ({ request }) =>
      respond(server.buyTheme(server.signedIn(), await request.json())),
    ),
    http.put<AccountPath, TierSettings>("*/accounts/:accountId/tier", async ({ params, request }) =>
      respond(server.setTier(server.signedIn(), params.accountId, await request.json())),
    ),
    // Before "*/reading-sessions/:readingSessionId", which matches this path too. A parent who looks makes no
    // question, so no assessment worker answers after it.
    http.get<AccountPath & ReadingSessionPath>("*/accounts/:accountId/reading-sessions/:readingSessionId", ({ params }) =>
      respond(server.getReadingSessionOfReader(server.signedIn(), params.accountId, params.readingSessionId)),
    ),
    // Before "*/books" and "*/reading-sessions", which match these paths too.
    http.get<AccountPath>("*/accounts/:accountId/books", ({ params }) => {
      const told = server.listBooksOfReader(server.signedIn(), params.accountId);
      return respond(told.kind === "confirmed" ? { ...told, data: { books: told.data } } : told);
    }),
    http.get<AccountPath>("*/accounts/:accountId/reading-sessions", ({ params, request }) => {
      const asked = new URL(request.url).searchParams;
      const told = server.listReadingSessionsOfReader(
        server.signedIn(),
        params.accountId,
        Number(asked.get("page") ?? "1"),
        asked.get("book") ?? undefined,
      );
      return respond(told.kind === "confirmed" ? { ...told, data: { ...told.data } } : told);
    }),
    http.put<ReadingSessionPath, Completion>(
      "*/reading-sessions/:readingSessionId/completion",
      async ({ params, request }) =>
        respond(server.completeWithoutSummary(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    http.get("*/books", () => {
      const listed = server.listBooks(server.signedIn());
      return respond(listed.kind === "confirmed" ? { ...listed, data: { books: listed.data } } : listed);
    }),
    http.post<PathParams, NewBook>("*/books", async ({ request }) =>
      respond(server.addBook(server.signedIn(), await request.json()), 201),
    ),
    http.post<PathParams, BookSearch>("*/book-searches", async ({ request }) => {
      const found = server.searchBooks(server.signedIn(), await request.json());
      return respond(found.kind === "confirmed" ? { ...found, data: found.data } : found);
    }),
    http.post<PathParams, BookPhoto>("*/books/photo-recognitions", async ({ request }) =>
      respond(server.recognisePhoto(server.signedIn(), await request.json())),
    ),
    http.post<PathParams, RecognitionText>("*/text-recognitions", async ({ request }) =>
      respond(server.recogniseText(server.signedIn(), await request.json())),
    ),
    http.delete<BookPath>("*/books/:bookId", ({ params }) => {
      const deleted = server.deleteBook(server.signedIn(), params.bookId);
      if (deleted.kind === "confirmed") {
        return new HttpResponse(null, { status: 204 });
      }
      // The book is what the URL names here, so an unknown one is not found.
      return deleted.code === "book_unknown" ? HttpResponse.json({ code: deleted.code }, { status: 404 }) : respond(deleted);
    }),
    http.get<BookPath>("*/books/:bookId/cover", ({ params }) =>
      respondWithCover(server.getBookCover(server.signedIn(), params.bookId)),
    ),
    http.get<CoverPath>("*/catalogue-covers/:coverId", ({ params }) =>
      respondWithCover(server.getCatalogueCover(server.signedIn(), params.coverId)),
    ),
    http.put<ReadingSessionPath, ReadingStart>("*/reading-sessions/:readingSessionId", async ({ params, request }) =>
      respond(server.startReadingSession(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    http.put<ReadingSessionPath, ReadingStop>(
      "*/reading-sessions/:readingSessionId/stop",
      async ({ params, request }) =>
        respond(server.stopReading(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    http.put<ReadingSessionPath, NewSummary>(
      "*/reading-sessions/:readingSessionId/summary",
      async ({ params, request }) =>
        respond(server.submitSummary(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    http.put<ScanPath, PagePhoto>(
      "*/reading-sessions/:readingSessionId/scans/:scanId",
      async ({ params, request }) =>
        respond(
          server.scanPages(server.signedIn(), params.readingSessionId, params.scanId, await request.json()),
        ),
    ),
    http.delete<ScanPath>("*/reading-sessions/:readingSessionId/scans/:scanId", ({ params }) => {
      const removed = server.removeScan(server.signedIn(), params.readingSessionId, params.scanId);
      return removed.kind === "confirmed" ? new HttpResponse(null, { status: 204 }) : respond(removed);
    }),
    http.put<BookPath, BookFinished>("*/books/:bookId/finished", async ({ params, request }) => {
      const finished = server.finishBook(server.signedIn(), params.bookId, await request.json());
      return finished.kind === "confirmed" ? new HttpResponse(null, { status: 204 }) : respond(finished);
    }),
    http.get("*/reading-sessions", () => {
      const listed = server.listUnfinishedReadingSessions(server.signedIn());
      return respond(
        listed.kind === "confirmed" ? { ...listed, data: { readingSessions: [...listed.data] } } : listed,
      );
    }),
    http.get("*/bookmarks", () => {
      const listed = server.listBookmarks(server.signedIn());
      return respond(listed.kind === "confirmed" ? { ...listed, data: { bookmarks: [...listed.data] } } : listed);
    }),
    http.get("*/balance", () => respond(server.getBalance(server.signedIn()))),
    http.post<PathParams, ChallengeDay>("*/challenge", async ({ request }) =>
      respond(server.askChallenge(server.signedIn(), await request.json())),
    ),
    http.put<ChallengePath, ChallengeAnswer>("*/challenges/:challengeId/answer", async ({ params, request }) =>
      respond(server.answerChallenge(server.signedIn(), params.challengeId, await request.json())),
    ),
    http.put<ChallengePath & { readonly questionId: string }, Answer>(
      "*/challenges/:challengeId/answers/:questionId",
      async ({ params, request }) =>
        respond(
          server.answerChallengeQuestion(server.signedIn(), params.challengeId, params.questionId, await request.json()),
        ),
    ),
    http.get<ReadingSessionPath>("*/reading-sessions/:readingSessionId/word-suggestions", ({ params }) => {
      const suggested = server.suggestWords(server.signedIn(), params.readingSessionId);
      return respond(
        suggested.kind === "confirmed"
          ? {
              ...suggested,
              data: { underlined: [...suggested.data.underlined], suggested: [...suggested.data.suggested] },
            }
          : suggested,
      );
    }),
    http.get("*/unknown-words", ({ request }) => {
      const page = Number(new URL(request.url).searchParams.get("page") ?? "1");
      return respond(server.listUnknownWords(server.signedIn(), page));
    }),
    http.get<AccountPath>("*/accounts/:accountId/reading", ({ params }) => {
      const told = server.getReadingOfReader(server.signedIn(), params.accountId);
      return respond(told.kind === "confirmed" ? { ...told, data: { ...told.data, days: [...told.data.days] } } : told);
    }),
    // Before "*/statistics", which matches this path too.
    http.get<AccountPath>("*/accounts/:accountId/statistics", ({ params }) => {
      const told = server.getStatisticsOfReader(server.signedIn(), params.accountId);
      return respond(told.kind === "confirmed" ? { ...told, data: { ...told.data } } : told);
    }),
    http.get("*/statistics", () => {
      const listed = server.getStatistics(server.signedIn());
      return respond(listed.kind === "confirmed" ? { ...listed, data: { readingSessions: [...listed.data] } } : listed);
    }),
    http.get("*/statistics/days", () => {
      const listed = server.listDaysRead(server.signedIn());
      return respond(listed.kind === "confirmed" ? { ...listed, data: { days: [...listed.data] } } : listed);
    }),
    http.put<ReadingSessionPath, Timer>("*/reading-sessions/:readingSessionId/timer", async ({ params, request }) =>
      respond(server.recordTimer(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    http.get("*/finished-books", () => {
      const listed = server.listFinishedBooks(server.signedIn());
      return respond(
        listed.kind === "confirmed"
          ? {
              ...listed,
              data: { finishedBooks: listed.data.map((book) => ({ ...book, statistics: [...book.statistics] })) },
            }
          : listed,
      );
    }),
    http.get<BookPath>("*/books/:bookId/progress", ({ params }) => {
      const progress = server.getBookProgress(server.signedIn(), params.bookId);
      if (progress.kind === "confirmed") {
        return HttpResponse.json({ statistics: progress.data });
      }
      // The book is what the URL names here, so an unknown one is not found.
      return progress.code === "book_unknown"
        ? HttpResponse.json({ code: progress.code }, { status: 404 })
        : respond(progress);
    }),
    http.put<ReadingSessionPath & { readonly language: string }>(
      "*/reading-sessions/:readingSessionId/retellings/:language",
      ({ params }) => respond(server.tellAgain(server.signedIn(), params.readingSessionId, params.language)),
    ),
    http.delete<ReadingSessionPath>("*/reading-sessions/:readingSessionId", ({ params }) => {
      const discarded = server.discardReadingSession(server.signedIn(), params.readingSessionId);
      return discarded.kind === "confirmed" ? new HttpResponse(null, { status: 204 }) : respond(discarded);
    }),
    http.put<ReadingSessionPath, AssessmentRequest>(
      "*/reading-sessions/:readingSessionId/assessment-request",
      async ({ params, request }) => {
        const told = server.requestAssessment(server.signedIn(), params.readingSessionId, await request.json());
        return told.kind === "confirmed" ? new HttpResponse(null, { status: 204 }) : respond(told);
      },
    ),
    http.put<ReadingSessionPath & { readonly questionId: string }, Answer>(
      "*/reading-sessions/:readingSessionId/answers/:questionId",
      async ({ params, request }) =>
        respond(
          server.answerQuestion(server.signedIn(), params.readingSessionId, params.questionId, await request.json()),
        ),
    ),
    http.put<ReadingSessionPath, StatedReadingTime>(
      "*/reading-sessions/:readingSessionId/reading-time",
      async ({ params, request }) =>
        respond(server.stateReadingTime(server.signedIn(), params.readingSessionId, await request.json())),
    ),
    // The assessment worker answers after each request for a reading session:
    // the first request with complete pages finds no questions, the next does.
    http.get<ReadingSessionPath>("*/reading-sessions/:readingSessionId", ({ params }) => {
      const answer = respond(server.getReadingSession(server.signedIn(), params.readingSessionId));
      server.assess();
      return answer;
    }),
  ];
}
