// The behaviour of the core server, for its two stand-ins: the fake core
// server of the tests (src/test/fakes.ts) and the mock household of
// `make run-web` (src/mock/household.ts). Both answer from this module, so a
// test and a walk through the app meet the same core server. It follows the
// rules of server/domain and server/application, bounds included, and tests
// them in the order of the core server. It never answers `request_malformed`:
// its input is typed. It holds one sign-in: that of the browser.
import type {
  BookLanguages,
  BookSearch,
  Credentials,
  NewBook,
  NewSummary,
  ProblemCode,
  ReadingSession,
  ReadingStart,
  ReadingStop,
} from "../api/generated/client.schemas";
import { languageCodeOf, type LanguageCode } from "../logic/languages";
import type { Account, Book, CandidatePage } from "../logic/ports";
import { candidatesFor, knowsCover } from "./catalogue";
import { coverBytes } from "./cover";

export interface RecordedReadingSession {
  /** The account that started the reading session. */
  readonly accountId: string;
  readonly readingSession: ReadingSession;
}

/** What the core server holds, as plain data that a stand-in can keep in the browser's storage. */
export interface Household {
  /** The account whose sign-in the browser holds, or null. */
  readonly signedIn: Account | null;
  /** Every account of the household, with the book languages that it set. */
  readonly accounts: readonly Account[];
  /** In the order in which they were added. */
  readonly books: readonly Book[];
  readonly readingSessions: readonly RecordedReadingSession[];
}

export const EMPTY_HOUSEHOLD: Household = { signedIn: null, accounts: [], books: [], readingSessions: [] };

// The bounds of server/domain (books.py, reading.py), which the OpenAPI
// description does not carry. tools/tests/test_repository_agreement.py fails
// when one differs from the server.
export const BOOK_TITLE_MAX_LENGTH = 200;
export const AUTHOR_MAX_LENGTH = 200;
export const SEARCH_MAX_LENGTH = 200;
export const SEARCH_PAGES = 10;
export const BOOK_PAGE_COUNT_MAX = 100_000;
export const BOOK_LANGUAGES_MAX = 10;
export const SUMMARY_MAX_LENGTH = 4000;

/** A search for this word finds the catalogue unavailable, so that a person sees what the app says then. */
export const OUTAGE_SEARCH = "outage";

/** The length as the core server counts it: in code points. */
function lengthOf(text: string): number {
  return Array.from(text).length;
}

/** The score of every summary, as the fixed LLM provider of a local assessment worker gives it. */
export const SCORE = 70;

/** The identifier that the core server gives the nth book of the household. */
export function bookIdOf(nth: number): string {
  return `00000000-0000-4000-9000-${String(nth).padStart(12, "0")}`;
}

/** As the core server orders accounts: by the lower-cased name in code-point order, then by identifier. */
function byName(one: Account, other: Account): number {
  const names: readonly [string, string] = [one.name.toLowerCase(), other.name.toLowerCase()];
  if (names[0] !== names[1]) {
    return names[0] < names[1] ? -1 : 1;
  }
  return one.id < other.id ? -1 : one.id > other.id ? 1 : 0;
}

/** The codes of the book languages, or the code of the refusal. As the core server: the list is checked as a whole, then each code. */
function bookLanguageCodes(texts: readonly string[]): readonly LanguageCode[] | ProblemCode {
  if (texts.length === 0) {
    return "book_languages_empty";
  }
  if (texts.length > BOOK_LANGUAGES_MAX) {
    return "book_languages_too_many";
  }
  const codes: LanguageCode[] = [];
  for (const text of texts) {
    const code = languageCodeOf(text);
    if (code === null) {
      return "language_malformed";
    }
    codes.push(code);
  }
  return new Set(codes).size < codes.length ? "book_languages_repeated" : codes;
}

/** What the core server answers: data, or the code of a refusal. */
export type Outcome<Data> =
  | { readonly kind: "confirmed"; readonly data: Data }
  | { readonly kind: "refused"; readonly code: ProblemCode };

/** Where a stand-in keeps the household between two requests. */
export interface HouseholdStore {
  readonly read: () => Household;
  readonly write: (household: Household) => void;
}

/** What differs between the stand-ins. */
export interface CoreServerRules {
  /** The account that the credentials sign in, or null when the core server rejects them. */
  readonly accountOf: (credentials: Credentials) => Account | null;
}

/**
 * The operations of the HTTP contract that the browser app calls. `sender` is
 * the account whose sign-in the request carries, or null.
 */
export interface CoreServer {
  /** The account whose sign-in the browser holds now, or null. */
  readonly signedIn: () => Account | null;
  /** Hold the sign-in of an account, or end the sign-in with null. */
  readonly holdSignIn: (account: Account | null) => void;
  readonly signIn: (credentials: Credentials) => Outcome<Account>;
  readonly signOut: () => Outcome<null>;
  readonly getAccount: (sender: Account | null) => Outcome<Account>;
  /** Only a parent may ask. The accounts come ordered by name. */
  readonly listAccounts: (sender: Account | null) => Outcome<readonly Account[]>;
  /** An account sets its own book languages, and a parent those of every account. */
  readonly setBookLanguages: (sender: Account | null, accountId: string, body: BookLanguages) => Outcome<Account>;
  readonly listBooks: (sender: Account | null) => Outcome<readonly Book[]>;
  readonly addBook: (sender: Account | null, book: NewBook) => Outcome<Book>;
  readonly searchBooks: (sender: Account | null, search: BookSearch) => Outcome<CandidatePage>;
  /** The JPEG of the cover of a book of the household. */
  readonly getBookCover: (sender: Account | null, bookId: string) => Outcome<Uint8Array>;
  /** The JPEG of the cover of a candidate. */
  readonly getCatalogueCover: (sender: Account | null, coverId: string) => Outcome<Uint8Array>;
  readonly startReadingSession: (
    sender: Account | null,
    readingSessionId: string,
    start: ReadingStart,
  ) => Outcome<ReadingSession>;
  readonly stopReading: (sender: Account | null, readingSessionId: string, stop: ReadingStop) => Outcome<ReadingSession>;
  readonly submitSummary: (
    sender: Account | null,
    readingSessionId: string,
    summary: NewSummary,
  ) => Outcome<ReadingSession>;
  readonly getReadingSession: (sender: Account | null, readingSessionId: string) => Outcome<ReadingSession>;
  /** The assessment worker answers: every completed reading session gets its assessment. */
  readonly assessSummaries: () => void;
}

function confirmed<Data>(data: Data): Outcome<Data> {
  return { kind: "confirmed", data };
}

function refused(code: ProblemCode): Outcome<never> {
  return { kind: "refused", code };
}

function isSameMoment(one: string, other: string | undefined): boolean {
  return other !== undefined && Date.parse(one) === Date.parse(other);
}

function isBefore(one: string, other: string): boolean {
  return Date.parse(one) < Date.parse(other);
}

/** What a write makes of a recorded reading session: its next state, or the code of a refusal. */
type Step = (readingSession: ReadingSession) => ReadingSession | ProblemCode;

// As the core server: a repeat at the same moment is answered with the recorded
// state until the summary; after it, a stop is refused.
function stopAt(stoppedAt: string): Step {
  return (readingSession) => {
    if (readingSession.state === "reading") {
      return isBefore(stoppedAt, readingSession.startedAt)
        ? "reading_session_stopped_before_start"
        : { ...readingSession, state: "awaiting_summary", stoppedAt };
    }
    return readingSession.state === "awaiting_summary" && isSameMoment(stoppedAt, readingSession.stoppedAt)
      ? readingSession
      : "reading_session_not_reading";
  };
}

// As the core server: the text is stored without its surrounding white space.
function summarize({ text, writtenAt }: NewSummary): Step {
  const trimmed = text.trim();
  return (readingSession) => {
    if (readingSession.state === "awaiting_summary") {
      if (trimmed === "") {
        return "summary_blank";
      }
      if (lengthOf(trimmed) > SUMMARY_MAX_LENGTH) {
        return "summary_too_long";
      }
      if (readingSession.stoppedAt !== undefined && isBefore(writtenAt, readingSession.stoppedAt)) {
        return "summary_written_before_stop";
      }
      return { ...readingSession, state: "completed", summary: { text: trimmed, writtenAt } };
    }
    const isRepeat =
      readingSession.summary?.text === trimmed && isSameMoment(writtenAt, readingSession.summary.writtenAt);
    return isRepeat ? readingSession : "reading_session_not_awaiting_summary";
  };
}

export function createCoreServer(store: HouseholdStore, rules: CoreServerRules): CoreServer {
  function change(next: (household: Household) => Household): void {
    store.write(next(store.read()));
  }

  function record(next: RecordedReadingSession): void {
    change((household) => ({
      ...household,
      readingSessions: [
        ...household.readingSessions.filter((other) => other.readingSession.id !== next.readingSession.id),
        next,
      ],
    }));
  }

  function recorded(readingSessionId: string): RecordedReadingSession | undefined {
    return store.read().readingSessions.find((other) => other.readingSession.id === readingSessionId);
  }

  /** Answer for the account whose sign-in the request carries. */
  function asSignedIn<Data>(sender: Account | null, answer: (account: Account) => Outcome<Data>): Outcome<Data> {
    return sender === null ? refused("not_signed_in") : answer(sender);
  }

  /** Take a reading session of the sender a step further, and answer with its state. */
  function step(sender: Account | null, readingSessionId: string, next: Step): Outcome<ReadingSession> {
    return asSignedIn(sender, (account) => {
      const found = recorded(readingSessionId);
      // A reading session of another account is unknown to this one.
      if (found?.accountId !== account.id) {
        return refused("reading_session_unknown");
      }
      const readingSession = next(found.readingSession);
      if (typeof readingSession === "string") {
        return refused(readingSession);
      }
      if (readingSession !== found.readingSession) {
        record({ ...found, readingSession });
      }
      return confirmed(readingSession);
    });
  }

  /** The account with the book languages that it holds now. */
  function currentOf(account: Account): Account {
    return store.read().accounts.find((other) => other.id === account.id) ?? account;
  }

  return {
    signedIn: () => store.read().signedIn,
    holdSignIn: (account) => {
      change((household) => ({
        ...household,
        signedIn: account,
        accounts:
          account === null || household.accounts.some((other) => other.id === account.id)
            ? household.accounts
            : [...household.accounts, account],
      }));
    },
    signIn: (credentials) => {
      const known = rules.accountOf(credentials);
      if (known === null) {
        return refused("credentials_rejected");
      }
      // The languages that the account set stay with the account.
      const account = store.read().accounts.find((other) => other.id === known.id) ?? known;
      change((household) => ({
        ...household,
        signedIn: account,
        accounts: household.accounts.some((other) => other.id === account.id)
          ? household.accounts
          : [...household.accounts, account],
      }));
      return confirmed(account);
    },
    signOut: () => {
      change((household) => ({ ...household, signedIn: null }));
      return confirmed(null);
    },
    getAccount: (sender) => asSignedIn(sender, (account) => confirmed(currentOf(account))),
    listAccounts: (sender) =>
      asSignedIn(sender, (account) =>
        account.role === "parent"
          ? confirmed([...store.read().accounts].sort(byName))
          : refused("not_a_parent"),
      ),
    setBookLanguages: (sender, accountId, { bookLanguages }) =>
      asSignedIn(sender, (account) => {
        // A reader gets this refusal first, so a reader cannot find out which accounts exist.
        if (account.id !== accountId && account.role !== "parent") {
          return refused("not_a_parent");
        }
        const target = store.read().accounts.find((other) => other.id === accountId);
        if (target === undefined) {
          return refused("account_not_found");
        }
        const codes = bookLanguageCodes(bookLanguages);
        if (typeof codes === "string") {
          return refused(codes);
        }
        const changed: Account = { ...target, bookLanguages: codes };
        change((household) => ({
          ...household,
          signedIn: household.signedIn?.id === accountId ? changed : household.signedIn,
          accounts: household.accounts.map((other) => (other.id === accountId ? changed : other)),
        }));
        return confirmed(changed);
      }),
    listBooks: (sender) => asSignedIn(sender, () => confirmed(store.read().books)),
    addBook: (sender, newBook) =>
      asSignedIn(sender, () => {
        const title = newBook.title.trim();
        if (title === "") {
          return refused("book_title_blank");
        }
        if (lengthOf(title) > BOOK_TITLE_MAX_LENGTH) {
          return refused("book_title_too_long");
        }
        const author = newBook.author?.trim() ?? "";
        if (lengthOf(author) > AUTHOR_MAX_LENGTH) {
          return refused("book_author_too_long");
        }
        const language = languageCodeOf(newBook.language);
        if (language === null) {
          return refused("language_malformed");
        }
        const { pageCount } = newBook;
        if (pageCount !== undefined && !(pageCount >= 1 && pageCount <= BOOK_PAGE_COUNT_MAX)) {
          return refused("book_page_count_out_of_range");
        }
        const { books } = store.read();
        // A cover that the catalogue does not give leaves the book without one.
        const hasCover = newBook.coverId !== undefined && knowsCover(newBook.coverId);
        const book: Book = {
          id: bookIdOf(books.length + 1),
          title,
          language,
          ...(author === "" ? {} : { author }),
          ...(pageCount === undefined ? {} : { pageCount }),
          hasCover,
        };
        change((household) => ({ ...household, books: [...household.books, book] }));
        return confirmed(book);
      }),
    // The order of the refusals is that of new_search in server/domain.
    searchBooks: (sender, { text, language, author, page = 1 }) =>
      asSignedIn(sender, () => {
        const search = text.trim();
        if (search === "") {
          return refused("book_search_blank");
        }
        if (lengthOf(search) > SEARCH_MAX_LENGTH) {
          return refused("book_search_too_long");
        }
        if (!Number.isInteger(page) || page < 1 || page > SEARCH_PAGES) {
          return refused("book_search_page_out_of_range");
        }
        const named = (author ?? "").trim();
        if (lengthOf(named) > AUTHOR_MAX_LENGTH) {
          return refused("book_search_author_too_long");
        }
        const code = language === undefined ? null : languageCodeOf(language);
        if (language !== undefined && code === null) {
          return refused("language_malformed");
        }
        if (search.toLowerCase() === OUTAGE_SEARCH) {
          return refused("book_catalogue_unavailable");
        }
        const found = candidatesFor(search, { language: code, author: named === "" ? null : named, page });
        return confirmed({ ...found, more: found.more && page < SEARCH_PAGES });
      }),
    getBookCover: (sender, bookId) =>
      asSignedIn(sender, () =>
        store.read().books.some((book) => book.id === bookId && book.hasCover)
          ? confirmed(coverBytes())
          : refused("book_cover_unknown"),
      ),
    getCatalogueCover: (sender, coverId) =>
      asSignedIn(sender, () => (knowsCover(coverId) ? confirmed(coverBytes()) : refused("book_cover_unknown"))),
    startReadingSession: (sender, readingSessionId, start) =>
      asSignedIn(sender, (account) => {
        if (!store.read().books.some((book) => book.id === start.bookId)) {
          return refused("book_unknown");
        }
        const found = recorded(readingSessionId);
        if (found !== undefined) {
          // The identifier is taken: a repeat gets the recorded state, another start a conflict.
          const { readingSession } = found;
          const isRepeat =
            found.accountId === account.id &&
            readingSession.bookId === start.bookId &&
            isSameMoment(start.startedAt, readingSession.startedAt);
          return isRepeat ? confirmed(readingSession) : refused("reading_session_conflict");
        }
        const readingSession: ReadingSession = { ...start, id: readingSessionId, state: "reading" };
        record({ accountId: account.id, readingSession });
        return confirmed(readingSession);
      }),
    stopReading: (sender, readingSessionId, { stoppedAt }) => step(sender, readingSessionId, stopAt(stoppedAt)),
    submitSummary: (sender, readingSessionId, summary) => step(sender, readingSessionId, summarize(summary)),
    getReadingSession: (sender, readingSessionId) => step(sender, readingSessionId, (readingSession) => readingSession),
    assessSummaries: () => {
      change((household) => ({
        ...household,
        readingSessions: household.readingSessions.map((other) =>
          other.readingSession.state === "completed" && other.readingSession.assessment === undefined
            ? { ...other, readingSession: { ...other.readingSession, assessment: { score: SCORE } } }
            : other,
        ),
      }));
    },
  };
}
