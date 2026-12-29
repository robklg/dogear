// What the logic needs from outside. main.tsx passes in the browser and the
// API module; tests pass in fakes.
import type { LanguageCode } from "./languages";
import type { Skill } from "./skills";
import type { Theme } from "./themes";
import type { Tier } from "./tiers";

/** The codes with which the core server refuses a request, as the HTTP contract lists them. */
export const problemCodes = [
  "request_malformed",
  "not_signed_in",
  "credentials_rejected",
  "book_title_blank",
  "book_title_too_long",
  "book_author_too_long",
  "book_page_count_out_of_range",
  "book_unknown",
  "book_read_too_much",
  "book_cover_unknown",
  "book_search_blank",
  "book_search_too_long",
  "book_search_page_out_of_range",
  "book_search_author_too_long",
  "book_catalogue_unavailable",
  "book_photo_too_large",
  "book_photo_malformed",
  "book_not_recognised",
  "book_recognition_unavailable",
  "language_malformed",
  "book_languages_empty",
  "book_languages_too_many",
  "book_languages_repeated",
  "not_a_parent",
  "account_not_found",
  "account_not_a_reader",
  "birth_date_out_of_range",
  "reading_session_completed_before_stop",
  "reading_session_unknown",
  "reading_session_conflict",
  "reading_session_discarded",
  "reading_session_completed",
  "reading_session_not_reading",
  "reading_session_not_awaiting_summary",
  "reading_session_stopped_before_start",
  "summary_blank",
  "summary_too_long",
  "summary_written_before_stop",
  "reading_session_not_stopped",
  "reading_intervals_out_of_order",
  "scan_conflict",
  "scans_too_many",
  "page_photo_too_large",
  "page_photo_malformed",
  "page_not_recognised",
  "page_reading_unavailable",
  "reading_session_not_completed",
  "retelling_unavailable",
  "question_unknown",
  "question_answered",
  "reading_time_too_long",
  "goals_empty",
  "challenge_unknown",
  "challenge_answered",
  "challenge_replaced",
  "theme_owned",
  "theme_not_for_sale",
  "balance_too_low",
  "theme_not_owned",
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

/**
 * What became of one request to the core server. Only "confirmed" and
 * "rejected" settle it: any other answer leaves open what the core server
 * would say, so the request can be repeated.
 */
export type Answer<Data, Code extends RejectionCode = RejectionCode> =
  | { readonly kind: "confirmed"; readonly data: Data }
  | { readonly kind: "rejected"; readonly code: Code }
  | { readonly kind: "notSignedIn" }
  /** The core server gave no answer: the network or something in between failed. */
  | { readonly kind: "unreachable" }
  /** The core server answered with a fault of its own, or outside the HTTP contract. */
  | { readonly kind: "failed" };

/**
 * The codes with which the core server refuses each operation of a reading
 * session. `recovery.ts` holds what follows from each, so a code that joins a
 * list does not compile without its recovery.
 */
export const codesOfOperation = {
  startReadingSession: [
    "request_malformed",
    "book_unknown",
    "reading_session_conflict",
    "reading_session_discarded",
  ],
  discardReadingSession: ["request_malformed", "reading_session_unknown", "reading_session_completed"],
  stopReading: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_not_reading",
    "reading_session_stopped_before_start",
  ],
  submitSummary: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_not_awaiting_summary",
    "summary_blank",
    "summary_too_long",
    "summary_written_before_stop",
    "reading_intervals_out_of_order",
  ],
  completeWithoutSummary: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_not_awaiting_summary",
    "reading_session_completed_before_stop",
    "reading_intervals_out_of_order",
  ],
  recordTimer: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_completed",
    "reading_intervals_out_of_order",
  ],
  finishBook: ["request_malformed", "book_unknown"],
  scanPages: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_not_stopped",
    "scan_conflict",
    "scans_too_many",
    "page_photo_too_large",
    "page_photo_malformed",
    "page_not_recognised",
    "page_reading_unavailable",
  ],
  removeScan: ["request_malformed", "reading_session_unknown", "scan_conflict"],
  requestAssessment: [
    "request_malformed",
    "language_malformed",
    "reading_session_unknown",
    "reading_session_not_completed",
  ],
  answerQuestion: ["request_malformed", "reading_session_unknown", "question_unknown", "question_answered"],
  stateReadingTime: [
    "request_malformed",
    "reading_session_unknown",
    "reading_session_not_completed",
    "reading_time_too_long",
  ],
} as const satisfies Readonly<Record<string, readonly RejectionCode[]>>;

export type SessionOperation = keyof typeof codesOfOperation;

/** The codes with which the core server refuses the operation. */
export type CodeOf<Name extends SessionOperation> = (typeof codesOfOperation)[Name][number];

export function isCodeOf<Name extends SessionOperation>(operation: Name, code: unknown): code is CodeOf<Name> {
  const codes: readonly RejectionCode[] = codesOfOperation[operation];
  return codes.some((known) => known === code);
}

/** The roles of an account, as the HTTP contract lists them. */
export const roles = ["reader", "parent"] as const;

export type Role = (typeof roles)[number];

export function isRole(value: unknown): value is Role {
  return roles.some((role) => role === value);
}

export interface Account {
  readonly id: string;
  readonly name: string;
  readonly role: Role;
  /** The languages of the books of the account, the first one first. Empty until the account sets them. */
  readonly bookLanguages: readonly LanguageCode[];
  /** What the account is asked. */
  readonly tier: Tier;
  /** The skills that the account chose to improve. A skill can be unknown to the app. Empty until it chooses. */
  readonly goals: readonly string[];
  /** For how many days the core server keeps the photos of pages (PRIV-006). Without it, it keeps none. */
  readonly photosKeptDays?: number;
  /** The theme of the account. A theme can be unknown to the app. Without one, the device decides. */
  readonly theme?: string;
  /** The language of the app for this account. Without one, the browser decides. */
  readonly appLanguage?: LanguageCode;
  /** The birth date of a reader, as the core server tells it to a parent only. */
  readonly birthDate?: string;
  /** The tier that a parent gave, told to a parent only. */
  readonly givenTier?: Tier;
  /** The tier of the age alone, told to a parent only, where there is a birth date. */
  readonly tierByAge?: Tier;
}

/** The birth date and the given tier that replace the earlier ones. One that is left out is cleared. */
export interface TierSettings {
  readonly birthDate?: string;
  readonly givenTier?: Tier;
}

export interface Credentials {
  readonly name: string;
  readonly password: string;
}

export interface AccountApi {
  signIn: (credentials: Credentials) => Promise<Answer<Account>>;
  signOut: () => Promise<Answer<unknown>>;
  getAccount: () => Promise<Answer<Account>>;
  /** Only a parent may ask. The accounts come ordered by name. */
  listAccounts: () => Promise<Answer<readonly Account[]>>;
  /** Replace the book languages of an account. An account sets its own, and a parent those of every account. */
  setBookLanguages: (accountId: string, bookLanguages: readonly LanguageCode[]) => Promise<Answer<Account>>;
  /** Replace the app language of an account, or clear it with null. Who may is as for the book languages. */
  setAppLanguage: (accountId: string, appLanguage: LanguageCode | null) => Promise<Answer<Account>>;
  /** Only a parent may set them, and only for a reader. */
  setTier: (accountId: string, settings: TierSettings) => Promise<Answer<Account>>;
  /** Replace the goals of the account that is signed in. */
  setGoals: (goals: readonly Skill[]) => Promise<Answer<Account>>;
  /** Replace the theme of the account that is signed in, or clear it with null. */
  setTheme: (theme: Theme | null) => Promise<Answer<Account>>;
}

/** The idempotent writes of a reading session. A moment is an ISO 8601 date-time. */
export interface ReadingSessionWrites {
  startReadingSession: (
    readingSessionId: string,
    start: { readonly bookId: string; readonly startedAt: string; readonly goals?: readonly Skill[] },
  ) => Promise<Answer<unknown, CodeOf<"startReadingSession">>>;
  stopReading: (
    readingSessionId: string,
    stop: { readonly stoppedAt: string },
  ) => Promise<Answer<unknown, CodeOf<"stopReading">>>;
  /** Record the whole list of reading intervals of a reading session. The core server keeps the union. */
  recordTimer: (
    readingSessionId: string,
    intervals: readonly ReadingInterval[],
  ) => Promise<Answer<unknown, CodeOf<"recordTimer">>>;
  submitSummary: (
    readingSessionId: string,
    summary: {
      readonly text: string;
      readonly writtenAt: string;
      readonly intervals?: readonly ReadingInterval[];
      readonly unknownWords?: readonly NamedWord[];
    },
  ) => Promise<Answer<unknown, CodeOf<"submitSummary">>>;
  completeWithoutSummary: (
    readingSessionId: string,
    completion: {
      readonly completedAt: string;
      readonly intervals?: readonly ReadingInterval[];
      readonly unknownWords?: readonly NamedWord[];
    },
  ) => Promise<Answer<unknown, CodeOf<"completeWithoutSummary">>>;
  finishBook: (
    bookId: string,
    finished: { readonly finishedAt: string },
  ) => Promise<Answer<unknown, CodeOf<"finishBook">>>;
  /** Delete a reading session that is not handed in. A later start with its identifier is refused. */
  discardReadingSession: (readingSessionId: string) => Promise<Answer<unknown, CodeOf<"discardReadingSession">>>;
  /** Tell that every photo of a handed-in reading session has its answer, so its questions are made. */
  requestAssessment: (
    readingSessionId: string,
    request: { readonly language: string },
  ) => Promise<Answer<unknown, CodeOf<"requestAssessment">>>;
  answerQuestion: (
    readingSessionId: string,
    questionId: string,
    answer: { readonly option: number },
  ) => Promise<Answer<unknown, CodeOf<"answerQuestion">>>;
  /** State how long the reader read in a handed-in reading session. A new time replaces the earlier one. */
  stateReadingTime: (
    readingSessionId: string,
    stated: { readonly minutes: number },
  ) => Promise<Answer<unknown, CodeOf<"stateReadingTime">>>;
}

/** How long the reader read, as the core server counts it. */
export interface RecordedReadingTime {
  /** The full minutes that count. */
  readonly minutes: number;
  /** Whether the likely time counts because the timer ran far longer, so the reader is asked for theirs. */
  readonly asked: boolean;
}

/** A question on what was read, with the answer that it takes to be right. */
export interface Question {
  readonly id: string;
  readonly text: string;
  readonly options: readonly string[];
  readonly rightOption: number;
  /** The sentence of the book that answers it. */
  readonly quote: string;
  readonly page?: number;
  readonly chosenOption?: number;
}

/**
 * A question about what an unknown word means in its sentence. Its quote is empty where the app found the word on
 * no page: it then asks for the general meaning.
 */
export interface WordQuestion extends Question {
  /** Whether the word is one of an earlier reading session. */
  readonly askedAgain: boolean;
  /** The next three are missing where the book of an earlier word was deleted. */
  readonly word?: string;
  readonly explanation?: string;
  readonly bookId?: string;
}

/** The ways in which a reader names an unknown word. */
export const wordWays = ["typed", "suggested", "underlined"] as const;

export type WordWay = (typeof wordWays)[number];

export interface NamedWord {
  readonly text: string;
  readonly way: WordWay;
}

/** Words of a passage that a reader may not know. */
export interface WordSuggestions {
  readonly underlined: readonly string[];
  readonly suggested: readonly string[];
}

/** A word of the collection of a reader. */
export interface UnknownWord {
  readonly id: string;
  readonly text: string;
  /** The book language of the word. */
  readonly language: string;
  readonly bookId: string;
  readonly learned: boolean;
  /**
   * Missing until a model has written it. The sentence and its page come with it, except with a general
   * explanation: that of a word that the app found on no page.
   */
  readonly explanation?: string;
  readonly quote?: string;
  readonly page?: number;
}

export interface UnknownWordPage {
  readonly words: readonly UnknownWord[];
  readonly total: number;
  readonly learned: number;
}

export interface WordsApi {
  suggestWords: (readingSessionId: string) => Promise<Answer<WordSuggestions>>;
  /** The words of the signed-in account, the one named last first, one page from 1. */
  listUnknownWords: (page: number) => Promise<Answer<UnknownWordPage>>;
}

/** One thing that the summary of a reading session got wrong or left out. */
export interface SummaryFinding {
  /** `misunderstanding` or `missing`. A kind that the app does not know shows as its text. */
  readonly kind: string;
  readonly text: string;
  /** The words of the summary that it is about, where it is about some. */
  readonly summaryQuote?: string;
  /** The sentence of the book that shows it. */
  readonly quote: string;
  readonly page?: number;
}

/** The points of one thing that a reader did. A key can be unknown to the app. */
export interface EarnedPart {
  readonly key: string;
  readonly points: number;
  /** The limit of the day left out part of it. */
  readonly limited?: boolean;
}

/** What one reading session earned. */
export interface Earned {
  readonly points: number;
  /** Their points add up to `points`. */
  readonly parts: readonly EarnedPart[];
}

/** The edge of the photo at which the top of a page lies, where the page does not stand upright. */
export type Orientation = "right" | "bottom" | "left";

/** One page that was read on a photo. */
export interface ScannedPage {
  /** The number that the page prints, where it shows one. */
  readonly number?: number;
  readonly words: number;
  readonly orientation?: Orientation;
}

export interface ScannedPages {
  readonly pages: readonly ScannedPage[];
}

export interface ScanApi {
  /** A repeat with the same identifier answers with the recorded pages. */
  scanPages: (
    readingSessionId: string,
    scanId: string,
    photo: Photo,
    takenAt: string,
    /** The photo that this one was taken in place of. */
    retakeOf?: string,
  ) => Promise<Answer<ScannedPages, CodeOf<"scanPages">>>;
  /** Remove the pages of a photo. A repeat, and a photo that was never stored, change nothing. */
  removeScan: (readingSessionId: string, scanId: string) => Promise<Answer<undefined, CodeOf<"removeScan">>>;
}

export interface Book {
  readonly id: string;
  readonly title: string;
  readonly language: LanguageCode;
  readonly author?: string;
  readonly pageCount?: number;
  /** Whether the core server holds a cover of the book. */
  readonly hasCover: boolean;
}

export interface NewBook {
  readonly title: string;
  readonly language: LanguageCode;
  readonly author?: string;
  readonly pageCount?: number;
  /** The cover of the candidate that the book was chosen from. */
  readonly coverId?: string;
}

/** What a search asks. The core server holds the bounds of the page and the author. */
export interface SearchRequest {
  readonly text: string;
  readonly language?: LanguageCode;
  readonly author?: string;
  /** From 1, five candidates to a page. */
  readonly page: number;
}

/** One page of candidates, and whether a next page exists. */
export interface CandidatePage {
  readonly candidates: readonly Candidate[];
  readonly more: boolean;
}

/** A book of the catalogue that matches a search. */
export interface Candidate {
  readonly title: string;
  readonly author?: string;
  readonly language?: LanguageCode;
  /** Who translated the edition, when the catalogue names a translator. */
  readonly translator?: string;
  /** Who published the edition, when the catalogue names a publisher. */
  readonly publisher?: string;
  /** The year of the edition, when the catalogue names it. */
  readonly year?: number;
  /** The authors one by one; empty when the catalogue knows none. */
  readonly authors: readonly string[];
  /** The page count of the edition that matches. */
  readonly pageCount?: number;
  /** Page counts of other editions. */
  readonly otherPageCounts: readonly number[];
  readonly coverId?: string;
}

/** Where the browser finds a cover. The address is the core server's: the browser never contacts the catalogue. */
export interface Covers {
  /** The cover of a book of the household. */
  readonly ofBook: (bookId: string) => string;
  /** The cover of a candidate. */
  readonly ofCandidate: (coverId: string) => string;
}

/** What an LLM read of a book. A part that it could not read is missing. */
export interface Recognition {
  readonly title?: string;
  readonly author?: string;
  readonly translator?: string;
  /** The ISBN-10 or ISBN-13 without hyphens. */
  readonly isbn?: string;
  readonly language?: LanguageCode;
}

/** The formats of a photo that the core server reads. */
export type PhotoMediaType = "image/jpeg" | "image/png" | "image/webp";

/** A photo of a cover, ready to send. */
export interface Photo {
  readonly bytes: Uint8Array;
  readonly mediaType: PhotoMediaType;
}

/** A rectangle of a turned photo, as shares of its width and height. */
export interface Region {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

/** How often a photo is turned by a quarter, clockwise. */
export type Quarters = 0 | 1 | 2 | 3;

/** What is taken from a photo: it is turned first, and then cut. */
export interface PhotoPart {
  readonly quarters: Quarters;
  readonly region: Region;
}

/** Makes a photo of the device small enough to send. */
export interface PhotoScaler {
  /** The photo, or a part of it, at most 2,048 px on its long edge, as a JPEG; null when the image cannot be read. */
  readonly scale: (image: Blob, part?: PhotoPart) => Promise<Photo | null>;
}

/** What became of a photo of pages, as far as the core server has said. */
export type StoredOutcome =
  | { readonly kind: "read"; readonly pages: readonly ScannedPage[] }
  | { readonly kind: "notSent" }
  | { readonly kind: "refused"; readonly code: RejectionCode };

/** What the core server knows a photo by, and under whose sign-in it may be told of it. */
export interface RecordedPhoto {
  readonly id: string;
  readonly sessionId: string;
  /** The account of the reading session: it is sent under no other sign-in. */
  readonly accountId: string;
}

/** The reader turned the photo, the app made it by turning, or the app tried to turn it and kept it as it is. */
export type Turned = "reader" | "app" | "tried";

export type StoredPhoto =
  | (RecordedPhoto & {
      readonly kind: "photo";
      readonly takenAt: string;
      /** The photo as it is sent. */
      readonly photo: Photo;
      readonly outcome: StoredOutcome;
      /** The photo that this one was taken in place of. */
      readonly retakeOf?: string;
      /** The reader said that the photo needs no retake. */
      readonly isFine?: boolean;
      /** The camera has asked to take it again, or it was itself taken in place of another one. */
      readonly asked?: boolean;
      /** Where this photo is a region or a turned photo: the photo that it was made from, and how. */
      readonly part?: PhotoPart & { readonly whole: Photo };
      /** The photo that is removed once this one is read and kept. */
      readonly replaces?: string;
      /** Who turned it: the reader, or the app, which tries it once. */
      readonly turning?: Turned;
    })
  /** A photo that the reader removed, until the core server has answered. */
  | (RecordedPhoto & { readonly kind: "removal" });

/**
 * The photos of pages that the device keeps. No call fails: a store that
 * refuses reports a fault, and `all` then gives what it could read.
 */
export interface PhotoStore {
  /** Keep the record in place of any record of its identifier. Calls take effect in the order in which they are made. */
  readonly put: (record: StoredPhoto) => Promise<void>;
  readonly delete: (id: string) => Promise<void>;
  /** Every record, of every account, as the store holds it: `parseStoredPhotos` checks them. */
  readonly all: () => Promise<readonly unknown[]>;
}

export interface BookApi {
  /** Idempotent: a repeat finds no book, which is `book_unknown`. */
  deleteBook: (bookId: string) => Promise<Answer<unknown>>;
  /** The books that the account sees, in the order in which they were added. */
  listBooks: () => Promise<Answer<readonly Book[]>>;
  /** Not idempotent: a repeat adds the book a second time. */
  addBook: (book: NewBook) => Promise<Answer<Book>>;
  /** Not repeated by the logic. The candidates come best match first. */
  searchBooks: (search: SearchRequest) => Promise<Answer<CandidatePage>>;
  /** Not repeated by the logic. The core server sends the photo to an LLM and keeps nothing of it. */
  recognisePhoto: (photo: Photo) => Promise<Answer<Recognition>>;
  /** Not repeated by the logic. The LLM splits a search text into a title and an author. */
  recogniseText: (text: string) => Promise<Answer<Recognition>>;
}

export interface CoverApi {
  /** The picture of the cover of a book of the household. */
  getBookCover: (bookId: string) => Promise<Answer<Blob>>;
}

/**
 * The covers that the device keeps for use without the core server. No call
 * fails: without a store, or when it refuses, a book shows its plain cover.
 */
export interface CoverStore {
  /** The books whose cover is kept, or null where the browser has no store for them. */
  readonly kept: () => Promise<readonly string[] | null>;
  readonly put: (bookId: string, cover: Blob) => Promise<void>;
  readonly remove: (bookId: string) => Promise<void>;
}

/** The time from one start of the timer to the next stop. A moment is an ISO 8601 date-time. */
export interface ReadingInterval {
  readonly startedAt: string;
  /** Missing while the timer runs. */
  readonly stoppedAt?: string;
}

/** What the logic reads of a reading session that the core server recorded. */
export interface RecordedReadingSession {
  readonly state: "reading" | "awaiting_summary" | "completed";
  /** The last stop. Missing while the reader reads. */
  readonly stoppedAt?: string;
  /** Present where there is more than one reading interval. */
  readonly intervals?: readonly ReadingInterval[];
  /** The goals in effect at its start. A skill can be unknown to the app. Present while there is one. */
  readonly goals?: readonly string[];
  /** The basic questions on what was read, in the order to ask them. Present while there is one. */
  readonly questions?: readonly Question[];
  /** The inferential questions, asked after the basic ones. Present while there is one. */
  readonly inferentialQuestions?: readonly Question[];
  /** The questions about words, asked after the inferential ones. Present while there is one. */
  readonly wordQuestions?: readonly WordQuestion[];
  /** What the summary got wrong or left out. Present once every question has its answer and there is one. */
  readonly summaryFindings?: readonly SummaryFinding[];
  /** Whether questions can still come. Present once the reading session is handed in. */
  readonly questionsAwaited?: boolean;
  /** Present once the reading session is handed in, where it has a day. */
  readonly earned?: Earned;
  /** Present once the reading session is handed in and no photo of it can still come. */
  readonly readingTime?: RecordedReadingTime;
  /** Present once a page is read. */
  readonly wordsRead?: number;
  readonly pagesRead?: number;
  readonly lastPage?: number;
  /** Present while a photo is better taken again. */
  readonly photosToRetake?: readonly PhotoToRetake[];
  /** Present while other photos show every page of a photo better. */
  readonly photosNotUsed?: readonly string[];
  /** What the passage takes from each photo that shows a page. Present once a page is read. */
  readonly photoPages?: readonly PhotoPages[];
  /** Present while pages are missing between photographed pages. */
  readonly missingPages?: readonly MissingPages[];
  /** Present while a page is missing between photos of which no page prints a number. */
  readonly missingBetweenPhotos?: readonly MissingBetweenPhotos[];
}

/** Two photos between which the text does not run on. */
export interface MissingBetweenPhotos {
  readonly afterScanId: string;
  readonly beforeScanId: string;
}

/** A place where pages are missing: between two page numbers, or between two photos without them. */
export type MissingPlace = MissingPages | MissingBetweenPhotos;

/** Pages between two page numbers that no photo shows. */
export interface MissingPages {
  readonly after: number;
  readonly before: number;
  readonly count: number;
}

/** A photo with a page that is better taken again. */
export interface PhotoToRetake {
  readonly scanId: string;
  readonly reason: "cut_off" | "unreadable";
}

/** What the passage takes from the pages of one photo, the left page first. */
export interface PhotoPages {
  readonly scanId: string;
  readonly pages: readonly PhotoPage[];
}

export interface PhotoPage {
  /** Whether the passage takes this page from this photo. */
  readonly given: boolean;
  /** The number of the page, also where another photo gives it. Absent where it has none or nothing confirms it. */
  readonly number?: number;
  /** Why the page is better taken again, where the photo gives it and it is. */
  readonly reason?: PhotoToRetake["reason"];
}

export interface ReadingSessionReads {
  getReadingSession: (readingSessionId: string) => Promise<Answer<RecordedReadingSession>>;
}

/** A reading session that is not handed in, as the core server lists it. */
export interface UnfinishedReadingSession {
  readonly id: string;
  readonly bookId: string;
  readonly startedAt: string;
  /** Missing while the reader reads. */
  readonly stoppedAt?: string;
  /** Present where there is more than one reading interval. */
  readonly intervals?: readonly ReadingInterval[];
  /** The goals in effect at its start. A skill can be unknown to the app. Present while there is one. */
  readonly goals?: readonly string[];
}

export interface UnfinishedReadingSessionApi {
  /** Those of the signed-in account, in the order in which they started. */
  listUnfinishedReadingSessions: () => Promise<Answer<readonly UnfinishedReadingSession[]>>;
}

/** Where a reader is in a book: the reading session handed in last since the book was last finished. */
export interface Bookmark {
  readonly bookId: string;
  readonly readingSessionId: string;
  readonly startedAt: string;
  readonly stoppedAt: string;
  /** Missing where no page number was read. */
  readonly lastPage?: number;
  /** Missing where no page was read. */
  readonly wordsRead?: number;
  /** The full minutes of the timer. Present where there is more than one reading interval. */
  readonly timerMinutes?: number;
  /** Whether story notes are stored or awaited, so a retelling may be had. */
  readonly hasStory: boolean;
  /** Missing on a bookmark that the device made and on one that an earlier version kept. */
  readonly earned?: Earned;
  /** Whether a question waits for its answer. Missing on a bookmark that the device made. */
  readonly openQuestions?: boolean;
  /** Missing as `openQuestions` is, and while a photo of the reading session can still come. */
  readonly readingTime?: RecordedReadingTime;
}

/** What the reader read in a reading session. The text is missing while the core server has none. */
export interface Retelling {
  /** The language that was asked for. */
  readonly language: string;
  readonly text?: string;
}

export interface BookmarkApi {
  /** Those of the signed-in account, one for each book that has one. */
  listBookmarks: () => Promise<Answer<readonly Bookmark[]>>;
  tellAgain: (readingSessionId: string, language: LanguageCode) => Promise<Answer<Retelling>>;
}

/** What one handed-in reading session tells for a graph. */
export interface ReadingSessionStatistics {
  readonly bookId: string;
  /** The day where the reader was, as `YYYY-MM-DD`. */
  readonly day: string;
  /** The language of the book. */
  readonly language: LanguageCode;
  /** Whether it is the first of its book, or the first since the reader finished it. */
  readonly startsBook: boolean;
  /** The statistics that it counts for, by their keys. */
  readonly statistics: readonly Statistic[];
}

/** A day on which the reader read, with the full minutes of that day. */
export interface DayRead {
  /** The day where the reader was, as `YYYY-MM-DD`. */
  readonly day: string;
  readonly minutes: number;
}

export interface StatisticsApi {
  /** Those of the newest handed-in reading sessions of the account, in the order of their starts. */
  getStatistics: () => Promise<Answer<readonly ReadingSessionStatistics[]>>;
  /** The newest days read of the account, the oldest first. */
  listDaysRead: () => Promise<Answer<readonly DayRead[]>>;
}

/** The book of the reading session of a reader that started last, handed in or not. */
export interface BookReadLast {
  readonly book: Book;
  /** The last page of its bookmark, where the bookmark prints a page number. */
  readonly lastPage?: number | undefined;
  readonly finished: boolean;
}

/** What a parent sees first of the reading of a reader. */
export interface ReadingOverview {
  /** The newest days read, the oldest first. */
  readonly days: readonly DayRead[];
  /** Missing until a day counts. */
  readonly streak?: Streak | undefined;
  /** Missing until a reading session started. */
  readonly bookReadLast?: BookReadLast | undefined;
}

export interface ReaderStatistics {
  readonly sessions: readonly ReadingSessionStatistics[];
  /** The title of each book in them, by the identifier of the book. */
  readonly titles: ReadonlyMap<string, string>;
}

/** What a parent is told of one reading session of a reader, handed in or not. */
export interface ReadingSessionOfReader {
  readonly id: string;
  readonly book: Book;
  /** The day where the reader was, as `YYYY-MM-DD`. */
  readonly day: string;
  readonly startedAt: string;
  readonly handedIn: boolean;
  /** Those that it has. A key can be unknown to the app. */
  readonly statistics: readonly Statistic[];
}

/** One page of the reading sessions of a reader, the one that started last first. */
export interface ReadingSessionsOfReader {
  readonly readingSessions: readonly ReadingSessionOfReader[];
  /** Whether there is a next page. */
  readonly more: boolean;
}

/** How a reader reads in one of their books. */
export interface BookOfReader {
  readonly book: Book;
  /** Missing where the bookmark prints no page number, or there is none. */
  readonly lastPage?: number;
  /** Present while the book is finished. */
  readonly finishedAt?: string;
  /** Those of the latest reading. Empty without a handed-in reading session. */
  readonly statistics: readonly Statistic[];
  /** The figures of the book, each left out below three reading sessions that have it. */
  readonly figures: readonly Statistic[];
  /** The same figures over other books of the same book language. */
  readonly usualFigures: readonly Statistic[];
}

/** A handed-in reading session of a reader, as a parent is told it: with its book, day and unknown words. */
export interface ReadingSessionInFull extends RecordedReadingSession {
  readonly id: string;
  readonly startedAt: string;
  readonly book: Book;
  /** The day where the reader was, as `YYYY-MM-DD`. */
  readonly day: string;
  /** Missing where the reader handed in without a summary. */
  readonly summary?: { readonly text: string };
  /** The words named in this reading session. Missing where the reader was not asked. */
  readonly unknownWords?: readonly UnknownWord[];
}

/** What a parent is told of the reading of a reader. Only a parent may ask, and only about a reader. */
export interface HouseholdReadingApi {
  getReadingOfReader: (readerId: string) => Promise<Answer<ReadingOverview>>;
  getReadingSessionOfReader: (readerId: string, readingSessionId: string) => Promise<Answer<ReadingSessionInFull>>;
  getStatisticsOfReader: (readerId: string) => Promise<Answer<ReaderStatistics>>;
  /** A page from 1, of one book where one is given. */
  listReadingSessionsOfReader: (
    readerId: string,
    page: number,
    bookId?: string,
  ) => Promise<Answer<ReadingSessionsOfReader>>;
  /** The book read last first. */
  listBooksOfReader: (readerId: string) => Promise<Answer<readonly BookOfReader[]>>;
}

/** A derived value of the core server. The key tells what the value counts and how it reads. */
export interface Statistic {
  readonly key: string;
  readonly value: number;
}

export interface BookProgressApi {
  /** The statistics of the signed-in account in a book since it last finished the book. A key can be unknown to the app. */
  getBookProgress: (bookId: string) => Promise<Answer<readonly Statistic[]>>;
}

/** A run of days without a gap on each of which the account read long enough. */
export interface Streak {
  readonly days: number;
  /** The last of them, as `YYYY-MM-DD` where the reader was. */
  readonly lastDay: string;
}

export interface AccountBalance {
  readonly points: number;
  /** The streak that ends on the last day that counts. Missing until a day counts. */
  readonly streak?: Streak | undefined;
}

export interface BalanceApi {
  /** The points and the streak of the signed-in account. */
  getBalance: () => Promise<Answer<AccountBalance>>;
}

/** What earns a theme that is not for sale, and how far the account is. */
export interface ThemeCondition {
  /** `streak_days`, `finished_books` or `met_challenges`. A kind can be unknown to the app. */
  readonly kind: string;
  readonly target: number;
  readonly reached: number;
}

/** A further theme as the core server offers it to an account: for sale with a price, or earned by a condition. */
export interface OfferedTheme {
  /** A theme can be unknown to the app. */
  readonly theme: string;
  readonly owned: boolean;
  readonly price?: number;
  readonly condition?: ThemeCondition;
}

export interface ThemeList {
  /** The balance of the account. */
  readonly points: number;
  /** In the order in which they are shown. */
  readonly themes: readonly OfferedTheme[];
}

export interface ThemeApi {
  /** The further themes of the signed-in account, with its balance. */
  listThemes: () => Promise<Answer<ThemeList>>;
  /** Buy a theme at the price that the person confirmed. The answer is the list after the purchase. */
  buyTheme: (theme: Theme, price: number) => Promise<Answer<ThemeList>>;
}

/** Something extra that the app offers a reader. The unit of its numbers follows from its kind. */
export interface Challenge {
  readonly id: string;
  /** A kind can be unknown to the app. */
  readonly kind: string;
  /** `offered`, `accepted` or `met`. A state can be unknown to the app. */
  readonly state: string;
  /** What it earns once it is met. */
  readonly points: number;
  readonly target: number;
  /** What the reader mostly does, in the unit of the target. */
  readonly usual?: number;
  /** How far the reader is, in the unit of the target. */
  readonly progress?: number;
  /** The last day of the offer while it is offered, and else of the run, as `YYYY-MM-DD`. */
  readonly lastDay: string;
  /** The book of a challenge of a reading speed. */
  readonly bookId?: string;
  /** The word questions of a check of earlier words, once it is accepted. */
  readonly questions?: readonly WordQuestion[];
}

/** The challenge of the account, where there is one to tell. */
export interface ChallengeOfDay {
  readonly challenge?: Challenge;
}

/** The answers of a reader to an offered challenge. */
export type ChallengeChoice = "accepted" | "postponed" | "skipped";

export interface ChallengeApi {
  /** The challenge of the date where the reader is. It makes an offer where one is due. */
  askChallenge: (day: string) => Promise<Answer<ChallengeOfDay>>;
  answerChallenge: (
    challengeId: string,
    answer: { readonly choice: ChallengeChoice; readonly answeredAt: string },
  ) => Promise<Answer<ChallengeOfDay>>;
  answerChallengeQuestion: (
    challengeId: string,
    questionId: string,
    answer: { readonly option: number },
  ) => Promise<Answer<ChallengeOfDay>>;
}

/** A book that the reader read to the end, with the statistics of that reading. */
export interface FinishedBook {
  readonly bookId: string;
  /** The moment of the last finish. */
  readonly finishedAt: string;
  /** Empty without a reading session. A key can be unknown to the app. */
  readonly statistics: readonly Statistic[];
}

export interface FinishedBooksApi {
  /** Those of the signed-in account, each book once, the one finished last first. */
  listFinishedBooks: () => Promise<Answer<readonly FinishedBook[]>>;
}

/** The pixels of a small copy of a picture. */
export interface CoverPixels {
  /** Red, green, blue and alpha of each pixel, or null where the picture does not load. It never rejects. */
  readonly of: (url: string) => Promise<Uint8ClampedArray | null>;
}

/** Every operation of the core server that the logic uses. */
export type Api = AccountApi &
  ReadingSessionWrites &
  BookApi &
  CoverApi &
  ReadingSessionReads &
  UnfinishedReadingSessionApi &
  BookmarkApi &
  BookProgressApi &
  FinishedBooksApi &
  BalanceApi &
  ChallengeApi &
  ThemeApi &
  StatisticsApi &
  HouseholdReadingApi &
  ScanApi &
  WordsApi;

export type Operation = keyof Api;

/** The part of the browser's `Storage` that the logic uses. */
export interface KeyValueStorage {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
}

export interface Clock {
  /** The current moment in milliseconds since the epoch. */
  now: () => number;
}

export interface Scheduler {
  /** Run the task once after the delay. The returned function cancels it. */
  schedule: (task: () => void, delayMilliseconds: number) => () => void;
}

export type UuidSource = () => string;

/** Where the browser is in its history: the path of the entry, and how deep the app wrote it. */
export interface HistoryEntry {
  readonly path: string;
  /** The number of screens before this one in the app, or null for an entry that the app did not write. */
  readonly depth: number | null;
}

/** The part of the browser's history that the logic uses. */
export interface BrowserHistory {
  readonly entry: () => HistoryEntry;
  /** Add an entry after the current one. */
  readonly push: (path: string, depth: number) => void;
  /** Change the current entry. */
  readonly replace: (path: string, depth: number) => void;
  /** Move by entries. The browser tells the app when it has moved. */
  readonly go: (delta: number) => void;
}
