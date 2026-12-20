// What the logic needs from outside. main.tsx passes in the browser and the
// API module; tests pass in fakes.

/** The codes with which the core server refuses a request, as the HTTP contract lists them. */
export const problemCodes = [
  "request_malformed",
  "not_signed_in",
  "credentials_rejected",
  "book_title_blank",
  "book_title_too_long",
  "book_page_count_out_of_range",
  "book_unknown",
  "language_malformed",
  "reading_session_unknown",
  "reading_session_conflict",
  "reading_session_not_reading",
  "reading_session_not_awaiting_summary",
  "reading_session_stopped_before_start",
  "summary_blank",
  "summary_too_long",
  "summary_written_before_stop",
] as const;

export type ProblemCode = (typeof problemCodes)[number];

/** Why the core server refused a request of an account that is signed in. */
export type RejectionCode = Exclude<ProblemCode, "not_signed_in">;

export function isProblemCode(value: unknown): value is ProblemCode {
  return problemCodes.some((code) => code === value);
}

export function isRejectionCode(value: unknown): value is RejectionCode {
  return value !== "not_signed_in" && isProblemCode(value);
}

/** What became of one request to the core server. */
export type Answer<Data> =
  | { readonly kind: "confirmed"; readonly data: Data }
  | { readonly kind: "rejected"; readonly code: RejectionCode }
  | { readonly kind: "notSignedIn" }
  /** No answer, a failure of the core server, or an answer outside the HTTP contract. */
  | { readonly kind: "unreachable" };

export interface Account {
  readonly id: string;
  readonly name: string;
  readonly role: "reader" | "parent";
}

export interface Credentials {
  readonly name: string;
  readonly password: string;
}

export interface AccountApi {
  signIn(credentials: Credentials): Promise<Answer<Account>>;
  signOut(): Promise<Answer<unknown>>;
  getAccount(): Promise<Answer<Account>>;
}

/** The idempotent writes of a reading session. A moment is an ISO 8601 date-time. */
export interface ReadingSessionWrites {
  startReadingSession(
    readingSessionId: string,
    start: { readonly bookId: string; readonly startedAt: string },
  ): Promise<Answer<unknown>>;
  stopReading(readingSessionId: string, stop: { readonly stoppedAt: string }): Promise<Answer<unknown>>;
  submitSummary(
    readingSessionId: string,
    summary: { readonly text: string; readonly writtenAt: string },
  ): Promise<Answer<unknown>>;
}

/** The part of the browser's `Storage` that the logic uses. */
export interface KeyValueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export interface Clock {
  /** The current moment in milliseconds since the epoch. */
  now(): number;
}

export interface Scheduler {
  /** Run the task once after the delay. The returned function cancels it. */
  schedule(task: () => void, delayMilliseconds: number): () => void;
}

export type UuidSource = () => string;
