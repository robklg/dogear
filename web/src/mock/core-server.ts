// The behaviour of the core server, for its two stand-ins: the fake core
// server of the tests (src/test/fakes.ts) and the mock household of
// `make run-web` (src/mock/household.ts). Both answer from this module, so a
// test and a walk through the app meet the same core server. It follows the
// rules of server/domain and server/application, bounds included, and tests
// them in the order of the core server. It never answers `request_malformed`:
// its input is typed. It holds one sign-in: that of the browser.
import type {
  AppLanguage,
  BookFinished,
  BookLanguages,
  BookPhoto,
  BookSearch,
  Completion,
  Credentials,
  NewBook,
  NewSummary,
  PagePhoto,
  ProblemCode,
  ReadingSession,
  ReadingStart,
  ReadingStop,
  ReadingInterval,
  DayRead,
  Recognition,
  RecognitionText,
  Scan,
  ScannedPage,
  TierSettings,
  Goals,
  ThemeChoice,
  ThemePurchase,
  Bookmark,
  Retelling,
  Answer as AnswerOfQuestion,
  AssessmentRequest,
  Balance,
  Question,
  StatedReadingTime,
  Statistic,
  NamedWord,
  UnknownWordPage,
  WordQuestion,
  WordSuggestions,
  ChallengeAnswer,
  ChallengeDay,
  ChallengeOfDay,
  TitleOfBook,
} from "../api/generated/client.schemas";
import { numbersOf } from "../logic/scanning";
import { wordKey } from "../logic/unknown-words";
import {
  answeredChallenge,
  answeredQuestion,
  challengeOfDay,
  pointsOfChallenges,
  type ChallengeStep,
  type HeldChallenge,
} from "./challenges";
import {
  collectionOf,
  HARD,
  keptWords,
  learnedOf,
  learnedUpTo,
  UNDERLINED,
  wordQuestionsOf,
  wordsOfSession,
  type WithWords,
} from "./words";
import { figuresOf, usualFiguresOf, type ForFigures } from "./figures";
import {
  countedMilliseconds,
  countedMinutes,
  earnedField,
  earnedOf,
  INFERENTIAL_QUESTIONS,
  isAwaited,
  isOpen,
  makesStreakDay,
  QUESTIONS,
  quizOf,
  readingTimeOf,
  scoreOf,
  statisticsOverTimeOf,
  streakMilliseconds,
  type Scored,
  type ScoredDay,
} from "./quiz";
import {
  endedTimer,
  recordedIntervals,
  recordTimer,
  timeOfDays,
  timerMilliseconds,
  withIntervals,
  type DayTime,
} from "./intervals";
import { languageCodeOf, type LanguageCode } from "../logic/languages";
import type {
  Account,
  Book,
  CandidatePage,
  FinishedBook,
  ReadingOverview,
  ReadingSessionStatistics,
  BookOfReader,
  ReadingSessionOfReader,
  ReadingSessionsOfReader,
  ThemeList,
} from "../logic/ports";
import { isOwned, offeredThemes, purchaseRefusal, type Reached } from "./themes";
import { skillsOf } from "../logic/skills";
import { tiers, type Tier } from "../logic/tiers";
import { candidatesFor, knowsCover } from "./catalogue";
import { coverBytes } from "./cover";

/** A reading session as a parent is told it: what its reader gets of it, with its book and day. */
export type ReadingSessionInFullAnswer = ReadingSession & { readonly book: Book; readonly day: string };

/** The body of a hand-in, whose lists are only read. */
type WithWordsBody<Body> = Omit<Body, "unknownWords" | "intervals"> & {
  readonly unknownWords?: readonly NamedWord[];
  readonly intervals?: readonly ReadingInterval[];
};

export interface RecordedReadingSession {
  /** The account that started the reading session. */
  readonly accountId: string;
  /** The date of its start where the reader was. Missing on one that was stored before days were. */
  readonly day?: string;
  readonly readingSession: ReadingSession;
  /** When the reader handed it in without a summary. */
  readonly completedAt?: string;
  /** Set where the summary came after the questions were made, so no finding is about it. */
  readonly summaryAfterQuestions?: boolean;
  /** The pages of each photo, by the identifier of the photo. */
  readonly scans?: Readonly<Record<string, readonly ScannedPage[]>>;
  /** The photos that are cut off. */
  readonly cutOff?: readonly string[];
  /** The photos whose text does not run on from the photo before. */
  readonly jumps?: readonly string[];
  /** The photo that each retake takes again, by the identifier of the retake. */
  readonly retakes?: Readonly<Record<string, string>>;
  /** The device told that every photo has its answer. */
  readonly pagesComplete?: boolean;
  /** The basic questions. Missing until the assessment worker answered. */
  readonly questions?: readonly Question[];
  readonly inferentialQuestions?: readonly Question[];
  /** The unknown words of the hand-in. Missing where the reader was not asked. */
  readonly namedWords?: readonly NamedWord[];
  /** The questions about words. Missing until the assessment worker answered. */
  readonly wordQuestions?: readonly WordQuestion[];
  /** The minutes that the reader stated. */
  readonly statedMinutes?: number;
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
  /** The identifiers of the reading sessions that a reader discarded. */
  readonly discarded: readonly string[];
  /** Whose book each book is. A book without an entry, as an earlier session stored it, is everyone's. */
  readonly bookOwners?: readonly { readonly bookId: string; readonly accountId: string }[];
  /** How many books were ever added, so that the identifier of a deleted book is not used again. */
  readonly booksAdded?: number;
  /** The books that a reader read to the end. Missing in a household that was stored without any. */
  readonly finishes?: readonly { readonly accountId: string; readonly bookId: string; readonly finishedAt: string }[];
  /** The challenges that were put into the household, the one offered last at the end. */
  readonly challenges?: readonly HeldChallenge[];
  /** The themes that accounts bought, each with the price paid. */
  readonly purchases?: readonly { readonly accountId: string; readonly theme: string; readonly price: number }[];
  /** Points that a test gave an account beside those that it earned. */
  readonly gifts?: readonly { readonly accountId: string; readonly points: number }[];
}

export const EMPTY_HOUSEHOLD: Household = {
  signedIn: null,
  accounts: [],
  books: [],
  readingSessions: [],
  discarded: [],
};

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
export const PHOTO_MAX_BYTES = 2 * 1024 * 1024;
export const SCAN_LIMIT = 60;
export const OLDEST_AGE = 120;
export const MOST_SESSIONS_DELETED = 10;
export const MOST_MINUTES_DELETED = 30;

/** The page that every photo of pages shows. */
const SCANNED: readonly ScannedPage[] = [{ number: 12, words: 11 }];
// The most that the core server reads of a photo route, as server/api/src/dogear_api/photo_upload.py:
// the photo in base64, and 1,024 characters around it.
const BODY_MAX_LENGTH = Math.ceil(PHOTO_MAX_BYTES / 3) * 4 + 1024;

/** A text for this word finds the LLM unavailable, so that a person sees what the app says then. */
export const OUTAGE_RECOGNITION = "unavailable";

/** The invented book that every photo shows: one that the catalogue holds. */
const PHOTOGRAPHED: Recognition = { title: "A Tale of 2 Owls", author: "Anna Tale", language: "en" };

/** A search for this word finds the catalogue unavailable, so that a person sees what the app says then. */
export const OUTAGE_SEARCH = "outage";

/** The length as the core server counts it: in code points. */
function lengthOf(text: string): number {
  return Array.from(text).length;
}

/** The identifier that the core server gives the nth book of the household. */
export function bookIdOf(nth: number): string {
  return `00000000-0000-4000-9000-${String(nth).padStart(12, "0")}`;
}

const PHOTO_MEDIA_TYPES: readonly string[] = ["image/jpeg", "image/png", "image/webp"];
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;
const BASE64_BLOCK = 4;
const JPEG_START = [0xff, 0xd8, 0xff];
const PNG_START = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

/** The size of the bytes that a base64 text of whole blocks holds. */
function decodedSize(base64: string): number {
  const padding = base64.endsWith("==") ? 2 : base64.endsWith("=") ? 1 : 0;
  return (base64.length / BASE64_BLOCK) * 3 - padding;
}

function startsWith(bytes: string, start: readonly number[], at = 0): boolean {
  return start.every((value, nth) => bytes.charCodeAt(at + nth) === value);
}

/** Whether the start of the photo is that of a JPEG, a PNG or a WebP, as media_type_of of server/domain. */
function isKnownFormat(base64: string): boolean {
  // Twelve bytes are sixteen characters of base64.
  const bytes = atob(base64.slice(0, 16).replace(/=+$/, ""));
  return (
    startsWith(bytes, JPEG_START) ||
    startsWith(bytes, PNG_START) ||
    (startsWith(bytes, [0x52, 0x49, 0x46, 0x46]) && startsWith(bytes, [0x57, 0x45, 0x42, 0x50], 8))
  );
}

/**
 * The photos to take again and those that are not used, left out while there
 * are none, and what each photo gives. The stand-in compares no pages: a photo
 * is used until it is taken again, and of a photo that is cut off the last page is.
 */
function photosOf({ scans = {}, cutOff = [], retakes = {} }: RecordedReadingSession): Partial<ReadingSession> {
  const shows = (scanId: string): boolean => (scans[scanId] ?? []).length > 0;
  const takenAgain = new Set(Object.entries(retakes).flatMap(([retake, of]) => (shows(retake) ? [of] : [])));
  const photosNotUsed = Object.keys(scans).filter((scanId) => shows(scanId) && takenAgain.has(scanId));
  const photosToRetake = cutOff
    .filter((scanId) => shows(scanId) && !takenAgain.has(scanId))
    .map((scanId) => ({ scanId, reason: "cut_off" as const }));
  const photoPages = Object.keys(scans)
    .filter(shows)
    .map((scanId) => ({
      scanId,
      pages: numbersOf(scans[scanId] ?? []).map((number, index, pages) => {
        const given = !takenAgain.has(scanId);
        const isCutOff = given && cutOff.includes(scanId) && index === pages.length - 1;
        return {
          given,
          ...(number === null ? {} : { number }),
          ...(isCutOff ? { reason: "cut_off" as const } : {}),
        };
      }),
    }));
  return {
    photoPages,
    ...(photosToRetake.length === 0 ? {} : { photosToRetake }),
    ...(photosNotUsed.length === 0 ? {} : { photosNotUsed }),
  };
}

/** The most pages that are named as missing in one place, as MOST_MISSING of server/derived. */
const MOST_MISSING = 2;

/** The missing pages by the numbers of the photos. The stand-in places no page without a number. */
function missingOf(numbers: readonly number[]): Partial<ReadingSession> {
  const sorted = [...new Set(numbers)].sort((one, other) => one - other);
  const missingPages = sorted.slice(1).flatMap((before, index) => {
    const after = sorted[index] ?? before;
    const count = before - after - 1;
    return count > 0 && count <= MOST_MISSING ? [{ after, before, count }] : [];
  });
  return missingPages.length === 0 ? {} : { missingPages };
}

/** The places between photos where a page is missing, where no photo shows a number. */
function missingBetweenOf({ scans = {}, jumps = [] }: RecordedReadingSession): Partial<ReadingSession> {
  const shown = Object.keys(scans).filter((scanId) => (scans[scanId] ?? []).length > 0);
  const missingBetweenPhotos = shown.slice(1).flatMap((beforeScanId, index) => {
    const afterScanId = shown[index] ?? beforeScanId;
    return jumps.includes(beforeScanId) ? [{ afterScanId, beforeScanId }] : [];
  });
  return missingBetweenPhotos.length === 0 ? {} : { missingBetweenPhotos };
}

/** A numbered page counts once. */
function eachPageOnce(pages: readonly ScannedPage[]): ReadonlyMap<number, ScannedPage> {
  return new Map(pages.map((page, nth) => [page.number ?? -nth, page]));
}

/** The words, the last page and what became of the photos, left out while there are none. */
function progressOf(found: RecordedReadingSession): Partial<ReadingSession> {
  const { scans = {} } = found;
  const pages = Object.values(scans).flat();
  if (pages.length === 0) {
    return {};
  }
  const counted = eachPageOnce(pages);
  const numbers = pages.flatMap((page) => page.number ?? []);
  return {
    ...photosOf(found),
    ...(numbers.length === 0 ? missingBetweenOf(found) : missingOf(numbers)),
    wordsRead: [...counted.values()].reduce((sum, page) => sum + page.words, 0),
    pagesRead: counted.size,
    ...(numbers.length === 0 ? {} : { lastPage: Math.max(...numbers) }),
  };
}

/** The title before and the author after the first " by " or " door ", or the whole text as the title. */
function recognitionOfText(text: string): Outcome<Recognition> {
  // The padding lets a separator at the start or at the end of the text match.
  const padded = ` ${text} `;
  const separator = /\s(?:by|door)\s/i.exec(padded);
  const title = (separator === null ? padded : padded.slice(0, separator.index)).trim();
  const author = separator === null ? "" : padded.slice(separator.index + separator[0].length).trim();
  return title === ""
    ? refused("book_not_recognised")
    : confirmed({ title, ...(author === "" ? {} : { author }) });
}

/** As the core server orders accounts: by the lower-cased name in code-point order, then by identifier. */
function byName(one: Account, other: Account): number {
  const names: readonly [string, string] = [one.name.toLowerCase(), other.name.toLowerCase()];
  if (names[0] !== names[1]) {
    return names[0] < names[1] ? -1 : 1;
  }
  return one.id < other.id ? -1 : one.id > other.id ? 1 : 0;
}

// The age limits of server/derived (tiers.py).
const AGE_FROM: Readonly<Record<Tier, number>> = { starter: 0, explorer: 9, navigator: 12 };

/** The day so many years later than a day of the form YYYY-MM-DD, in the same form. */
function yearsLater(day: string, years: number): string {
  return `${String(Number(day.slice(0, 4)) + years).padStart(4, "0")}${day.slice(4)}`;
}

/** The account as the core server holds it after a parent set these, or the code of the refusal. */
function withTier(account: Account, { birthDate, givenTier }: TierSettings): Account | ProblemCode {
  const { id, name, role, bookLanguages, goals, theme, appLanguage, photosKeptDays } = account;
  const today = new Date().toISOString().slice(0, 10);
  const tomorrow = new Date(Date.now() + 24 * 3_600_000).toISOString().slice(0, 10);
  if (birthDate !== undefined && (birthDate > tomorrow || birthDate < yearsLater(today, -OLDEST_AGE))) {
    return "birth_date_out_of_range";
  }
  const tierByAge =
    birthDate === undefined
      ? undefined
      : (tiers.filter((tier) => yearsLater(birthDate, AGE_FROM[tier]) <= today).at(-1) ?? "starter");
  // A given tier stands in place of the tier of the age (TIER-001).
  const tier = givenTier ?? tierByAge ?? "navigator";
  return {
    id,
    name,
    role,
    bookLanguages,
    tier,
    goals,
    ...(theme === undefined ? {} : { theme }),
    ...(appLanguage === undefined ? {} : { appLanguage }),
    ...(photosKeptDays === undefined ? {} : { photosKeptDays }),
    ...(birthDate === undefined ? {} : { birthDate }),
    ...(givenTier === undefined ? {} : { givenTier }),
    ...(tierByAge === undefined ? {} : { tierByAge }),
  };
}

/** The account as the viewer is told of it: only a parent learns a birth date and a given tier. */
function toldTo(viewer: Account, account: Account): Account {
  if (viewer.role === "parent") {
    return account;
  }
  const { id, name, role, bookLanguages, tier, goals, theme, appLanguage, photosKeptDays } = account;
  return {
    id,
    name,
    role,
    bookLanguages,
    tier,
    goals,
    ...(theme === undefined ? {} : { theme }),
    ...(appLanguage === undefined ? {} : { appLanguage }),
    ...(photosKeptDays === undefined ? {} : { photosKeptDays }),
  };
}

/** The account with this theme, or without one. */
function withTheme(account: Account, theme: string | undefined): Account {
  const changed: { -readonly [Key in keyof Account]: Account[Key] } = { ...account };
  if (theme === undefined) {
    delete changed.theme;
  } else {
    changed.theme = theme;
  }
  return changed;
}

/** The account with this app language, or without one. */
function withAppLanguage(account: Account, appLanguage: LanguageCode | null): Account {
  const changed: { -readonly [Key in keyof Account]: Account[Key] } = { ...account };
  if (appLanguage === null) {
    delete changed.appLanguage;
  } else {
    changed.appLanguage = appLanguage;
  }
  return changed;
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

/** The retelling of every reading session, as the fixed reteller of a local assessment worker writes it. */
export const RETELLING = "A fox saw a crow with a piece of cheese. The fox asked the crow to sing.";

function hasPages({ scans = {} }: RecordedReadingSession): boolean {
  return Object.values(scans).flat().length > 0;
}

/** The questions of all kinds. */
function askedOf(found: RecordedReadingSession): readonly Question[] {
  const { questions = [], inferentialQuestions = [], wordQuestions = [] } = found;
  return [...questions, ...inferentialQuestions, ...wordQuestions];
}

/** What a handed-in reading session tells of its words, or null where its book is gone. */
function withWordsOf(household: Household, found: RecordedReadingSession): WithWords | null {
  const book = household.books.find(({ id }) => id === found.readingSession.bookId);
  return book === undefined
    ? null
    : {
        readingSession: found.readingSession,
        language: book.language,
        day: dayOfRecorded(found),
        named: found.namedWords,
        questions: found.wordQuestions,
      };
}

/** The handed-in reading sessions of the account, in the order of their starts. */
function handedInOf(household: Household, accountId: string): readonly RecordedReadingSession[] {
  return household.readingSessions
    .filter((found) => found.accountId === accountId && found.readingSession.state === "completed")
    .sort((one, other) => (isEarlier(one.readingSession, other.readingSession) ? -1 : 1));
}

function wordsOfAccount(household: Household, accountId: string): readonly WithWords[] {
  return handedInOf(household, accountId).flatMap((found) => withWordsOf(household, found) ?? []);
}

/** The identifiers of the questions about words of a reading session. */
function wordQuestionId(readingSessionId: string): (nth: number) => string {
  return (nth) => `00000000-0000-4000-a000-${readingSessionId.slice(-10)}${String(nth).padStart(2, "0")}`;
}

/** The reading session with the questions that its goals ask. Without a page there is no text to ask about. */
function assessed(household: Household, found: RecordedReadingSession): RecordedReadingSession {
  const isPractised = found.readingSession.goals?.includes("comprehension") === true;
  const own = withWordsOf(household, found);
  const earlier = handedInOf(household, found.accountId)
    .filter((other) => isEarlier(other.readingSession, found.readingSession))
    .flatMap((other) => withWordsOf(household, other) ?? []);
  return {
    ...found,
    questions: hasPages(found) ? QUESTIONS : [],
    inferentialQuestions: hasPages(found) && isPractised ? INFERENTIAL_QUESTIONS : [],
    wordQuestions:
      hasPages(found) && own !== null ? wordQuestionsOf(own, earlier, wordQuestionId(found.readingSession.id)) : [],
  };
}

/** What a reading session tells by itself, without the other ones of its day. */
function factsOf(found: RecordedReadingSession): Scored {
  const { readingSession, questions, inferentialQuestions } = found;
  const { wordsRead: words = 0 } = progressOf(found);
  return {
    readingSession,
    hasPages: hasPages(found),
    isUntold: found.pagesComplete !== true,
    questions,
    inferentialQuestions,
    wordQuestions: found.wordQuestions,
    lookedForWords: found.namedWords !== undefined,
    words,
    stated: found.statedMinutes,
  };
}

/** Whether the first started before the second, and at the same moment has the lower identifier. */
function isEarlier(one: ReadingSession, other: ReadingSession): boolean {
  const apart = Date.parse(one.startedAt) - Date.parse(other.startedAt);
  return apart < 0 || (apart === 0 && one.id < other.id);
}

/** What a reading session has on each day, for the streak and the days read (SES-020). */
function streakTimes(found: RecordedReadingSession): readonly DayTime[] {
  return timeOfDays(found.readingSession, found.day, streakMilliseconds(factsOf(found)));
}

/** The reading time of the account on each day, those of unfinished reading sessions included. */
function timeByDay(household: Household, accountId: string): ReadonlyMap<string, number> {
  const times = new Map<string, number>();
  for (const found of household.readingSessions.filter((each) => each.accountId === accountId)) {
    for (const { day, milliseconds } of streakTimes(found)) {
      if (day !== undefined) {
        times.set(day, (times.get(day) ?? 0) + milliseconds);
      }
    }
  }
  return times;
}

/** The day this many days from a day of the calendar. */
function daysFrom(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00.000Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** The streak days of the account. */
function streakDaysOf(household: Household, accountId: string): ReadonlySet<string> {
  const times = [...timeByDay(household, accountId)];
  return new Set(times.filter(([, milliseconds]) => makesStreakDay(milliseconds)).map(([day]) => day));
}

/** The most streak days that followed each other. */
function longestStreak(days: ReadonlySet<string>): number {
  let longest = 0;
  for (const day of days) {
    let length = 1;
    while (days.has(daysFrom(day, length))) {
      length += 1;
    }
    longest = Math.max(longest, length);
  }
  return longest;
}

/** What the account has reached of the conditions of the earned themes. */
function reachedBy(household: Household, accountId: string): Reached {
  const finished = (household.finishes ?? []).filter((finish) => finish.accountId === accountId);
  return {
    streak_days: longestStreak(streakDaysOf(household, accountId)),
    finished_books: new Set(finished.map((finish) => finish.bookId)).size,
    met_challenges: (household.challenges ?? []).filter(
      (held) => held.accountId === accountId && held.challenge.state === "met",
    ).length,
  };
}

function boughtBy({ purchases = [] }: Household, accountId: string): readonly string[] {
  return purchases.filter((purchase) => purchase.accountId === accountId).map((purchase) => purchase.theme);
}

function themesOf(household: Household, accountId: string): ThemeList {
  return {
    points: balanceOf(household, accountId),
    themes: offeredThemes(boughtBy(household, accountId), reachedBy(household, accountId)),
  };
}

/** The streak that ends on the last streak day of the account, or undefined where no day counts. */
function streakOf(household: Household, accountId: string): Balance["streak"] {
  const counted = streakDaysOf(household, accountId);
  const lastDay = [...counted].sort().at(-1);
  if (lastDay === undefined) {
    return undefined;
  }
  let days = 1;
  while (counted.has(daysFrom(lastDay, -days))) {
    days += 1;
  }
  return { days, lastDay };
}

/** As `factsOf`, with what the other reading sessions of its reader tell of its days and the days before. */
function scoredOf(household: Household, found: RecordedReadingSession): Scored {
  const { accountId, day, readingSession } = found;
  const facts = factsOf(found);
  if (day === undefined) {
    return facts;
  }
  const others = handedInOf(household, accountId).filter((other) => other.readingSession.id !== readingSession.id);
  // Only one whose reading time is told takes the five points of a day from a later one (SCORE-007).
  const isTold = (other: RecordedReadingSession): boolean => readingTimeOf(factsOf(other)) !== undefined;
  const streakDays = streakDaysOf(household, accountId);
  const ownStreak = streakTimes(found);
  /** The parts that handed-in ones have on this day and started on it before this one. */
  function before(own: DayTime, partsOf: (other: RecordedReadingSession) => readonly DayTime[]): readonly DayTime[] {
    return others.flatMap((other) =>
      partsOf(other).filter(
        (part) =>
          part.day === own.day &&
          isEarlier(
            { ...other.readingSession, startedAt: part.startedAt },
            { ...readingSession, startedAt: own.startedAt },
          ),
      ),
    );
  }
  const counted = (other: RecordedReadingSession): readonly DayTime[] =>
    timeOfDays(other.readingSession, other.day, countedMilliseconds(factsOf(other)));
  const days = timeOfDays(readingSession, day, countedMilliseconds(facts)).map((own): ScoredDay => {
    const toldStreak = (other: RecordedReadingSession): readonly DayTime[] => (isTold(other) ? streakTimes(other) : []);
    const earlierStreak = sumOf(before(own, toldStreak).map((part) => part.milliseconds));
    const streakOwn = ownStreak.find((part) => part.day === own.day)?.milliseconds ?? 0;
    return {
      minutesBefore: sumOf(before(own, counted).map((part) => Math.floor(part.milliseconds / 60_000))),
      milliseconds: own.milliseconds,
      earnsStreak:
        own.day !== undefined &&
        streakDays.has(daysFrom(own.day, -1)) &&
        !makesStreakDay(earlierStreak) &&
        makesStreakDay(earlierStreak + streakOwn),
    };
  });
  return { ...facts, days };
}

/** What all handed-in reading sessions and met challenges of the account earned, less what it spent, at least zero. */
function balanceOf(household: Household, accountId: string): number {
  const ofSessions = sumOf(
    household.readingSessions
      .filter((found) => found.accountId === accountId && found.readingSession.state === "completed")
      .map((found) => earnedOf(scoredOf(household, found))?.points ?? 0),
  );
  const own = <Entry extends { readonly accountId: string }>(entries: readonly Entry[] = []): readonly Entry[] =>
    entries.filter((entry) => entry.accountId === accountId);
  const given = sumOf(own(household.gifts).map(({ points }) => points));
  const spent = sumOf(own(household.purchases).map(({ price }) => price));
  return Math.max(0, ofSessions + pointsOfChallenges(household.challenges ?? [], accountId) + given - spent);
}

function readingTimeField(scored: Scored): Pick<Bookmark, "readingTime"> {
  const readingTime = readingTimeOf(scored);
  return readingTime === undefined ? {} : { readingTime };
}

function bookmarkOf(household: Household, found: RecordedReadingSession): Bookmark {
  const { id, bookId, startedAt, stoppedAt = startedAt } = found.readingSession;
  const { lastPage, wordsRead } = progressOf(found);
  const scored = scoredOf(household, found);
  return {
    bookId,
    readingSessionId: id,
    startedAt,
    stoppedAt,
    ...(lastPage === undefined ? {} : { lastPage }),
    ...(wordsRead === undefined ? {} : { wordsRead }),
    ...(found.readingSession.intervals === undefined
      ? {}
      : { timerMinutes: Math.floor(timerMilliseconds(found.readingSession) / 60_000) }),
    hasStory: hasPages(found),
    score: scoreOf(scored),
    ...earnedField(scored),
    ...readingTimeField(scored),
    openQuestions: isOpen(askedOf(found)) || isAwaited(scored),
  };
}

/** The handed-in reading sessions of the account that stopped after it last finished their book. */
function handedInSinceFinish(
  { readingSessions, finishes = [] }: Household,
  accountId: string,
): readonly RecordedReadingSession[] {
  return readingSessions.filter((found) => {
    const { state, bookId, startedAt, stoppedAt = startedAt } = found.readingSession;
    const isBeforeFinish = finishes.some(
      (finish) =>
        finish.accountId === accountId && finish.bookId === bookId && isBefore(stoppedAt, finish.finishedAt),
    );
    return found.accountId === accountId && state === "completed" && !isBeforeFinish;
  });
}

function bookmarksOf(household: Household, account: Account): readonly Bookmark[] {
  const last = new Map<string, Bookmark>();
  for (const found of handedInSinceFinish(household, account.id)) {
    const bookmark = bookmarkOf(household, found);
    const other = last.get(bookmark.bookId);
    if (other === undefined || isBefore(other.stoppedAt, bookmark.stoppedAt)) {
      last.set(bookmark.bookId, bookmark);
    }
  }
  return [...last.values()];
}

function sumOf(numbers: readonly number[]): number {
  return numbers.reduce((sum, value) => sum + value, 0);
}

/** The book progress, with a score only where there is a reading session. */
function bookProgressOf(household: Household, account: Account, bookId: string): Statistic[] {
  return totalsOf(
    household,
    handedInSinceFinish(household, account.id).filter((found) => found.readingSession.bookId === bookId),
  );
}

/** When a handed-in reading session stopped. */
function stopOf({ readingSession }: RecordedReadingSession): string {
  return readingSession.stoppedAt ?? readingSession.startedAt;
}

/**
 * The books that the account finished and handed in nothing of since, each with
 * the statistics of the reading before its last finish (SES-012, SES-013).
 */
function finishedBooksOf(household: Household, account: Account): readonly FinishedBook[] {
  const mine = (household.finishes ?? []).filter((finish) => finish.accountId === account.id);
  const handedIn = household.readingSessions.filter(
    (found) => found.accountId === account.id && found.readingSession.state === "completed",
  );
  const bookIds = [...new Set(mine.map((finish) => finish.bookId))];
  return bookIds
    .flatMap((bookId) => {
      const finishes = mine
        .filter((finish) => finish.bookId === bookId)
        .map((finish) => finish.finishedAt)
        .sort((one, other) => Date.parse(one) - Date.parse(other));
      const finishedAt = finishes.at(-1) ?? "";
      const sessions = handedIn.filter((found) => found.readingSession.bookId === bookId);
      if (sessions.some((found) => !isBefore(stopOf(found), finishedAt))) {
        return [];
      }
      const counted = lastReadingOf(sessions, finishes);
      return [{ bookId, finishedAt, statistics: statisticsOfReading(household, counted) }];
    })
    .sort(
      (one, other) =>
        Date.parse(other.finishedAt) - Date.parse(one.finishedAt) || one.bookId.localeCompare(other.bookId),
    );
}

/** The sessions of the reading that ended with the last of these finishes, which are in their order. */
function lastReadingOf(
  sessions: readonly RecordedReadingSession[],
  finishes: readonly string[],
): readonly RecordedReadingSession[] {
  const last = sessions
    .map(stopOf)
    .sort((one, other) => Date.parse(one) - Date.parse(other))
    .at(-1);
  // The finish that began the last reading of the book.
  const from = finishes.filter((finish) => last !== undefined && !isBefore(last, finish)).at(-1);
  return sessions.filter((found) => from === undefined || !isBefore(stopOf(found), from));
}

function statisticsOfReading(household: Household, counted: readonly RecordedReadingSession[]): Statistic[] {
  return counted.length === 0 ? [] : totalsOf(household, counted);
}

function totalsOf(household: Household, counted: readonly RecordedReadingSession[]): Statistic[] {
  const scored = counted.map((found) => scoredOf(household, found));
  const points = sumOf(scored.map((each) => earnedOf(each)?.points ?? 0));
  return [
    { key: "reading_sessions", value: counted.length },
    { key: "reading_minutes", value: sumOf(scored.map(countedMinutes)) },
    { key: "pages", value: eachPageOnce(counted.flatMap(pagesOf)).size },
    ...aboveZero("points", points),
    ...aboveZero("days_read", new Set(counted.flatMap(daysReadOf)).size),
    ...aboveZero("average_pages", averagePages(counted)),
    ...aboveZero("words_learned", wordsLearnedIn(household, counted)),
  ];
}

/** A statistic that the core server leaves out while it is zero. */
function aboveZero(key: string, value: number): Statistic[] {
  return value === 0 ? [] : [{ key, value }];
}

function pagesOf(found: RecordedReadingSession): readonly ScannedPage[] {
  return Object.values(found.scans ?? {}).flat();
}

/** The pages of a reading session with pages, on average, rounded half up, or zero. */
function averagePages(counted: readonly RecordedReadingSession[]): number {
  const each = counted.map((found) => eachPageOnce(pagesOf(found)).size).filter((pages) => pages > 0);
  return each.length === 0 ? 0 : Math.floor((2 * sumOf(each) + each.length) / (2 * each.length));
}

function wordsLearnedIn(household: Household, counted: readonly RecordedReadingSession[]): number {
  const [any] = counted;
  return any === undefined
    ? 0
    : learnedOf(
        wordsOfAccount(household, any.accountId),
        new Set(counted.map((found) => found.readingSession.id)),
      );
}

/** The day of a reading session: without one, the date of its start in UTC (STAT-005). */
function dayOfRecorded({ day, readingSession }: RecordedReadingSession): string {
  return day ?? utcDate(readingSession.startedAt);
}

function utcDate(moment: string): string {
  return new Date(moment).toISOString().slice(0, 10);
}

/** The day of each reading interval that ended. */
function daysReadOf(found: RecordedReadingSession): readonly string[] {
  return streakTimes(found).map(({ day, startedAt }) => day ?? utcDate(startedAt));
}

const MOST_DAYS_READ = 400;

/** The days read of the account, each with the full minutes of each reading session on it (STAT-012). */
function daysRead(household: Household, accountId: string): DayRead[] {
  const minutes = new Map<string, number>();
  for (const found of household.readingSessions.filter((each) => each.accountId === accountId)) {
    const own = new Map<string, number>();
    for (const { day, startedAt, milliseconds } of streakTimes(found)) {
      const date = day ?? utcDate(startedAt);
      own.set(date, (own.get(date) ?? 0) + milliseconds);
    }
    for (const [day, milliseconds] of own) {
      minutes.set(day, (minutes.get(day) ?? 0) + Math.floor(milliseconds / 60_000));
    }
  }
  return [...minutes]
    .sort(([one], [other]) => one.localeCompare(other))
    .slice(-MOST_DAYS_READ)
    .map(([day, total]) => ({ day, minutes: total }));
}

const MOST_SESSIONS_OVER_TIME = 1000;

/**
 * Whether the reading session starts its book: the first that the account handed
 * in of it in the order of the stops, or the first since it finished it (STAT-003).
 */
function startsBook(household: Household, found: RecordedReadingSession): boolean {
  const { accountId, readingSession } = found;
  const { bookId } = readingSession;
  const stop = stopOf(found);
  const before = household.readingSessions
    .filter(
      (other) =>
        other.accountId === accountId &&
        other.readingSession.bookId === bookId &&
        other.readingSession.state === "completed" &&
        (isBefore(stopOf(other), stop) ||
          (isSameMoment(stopOf(other), stop) && other.readingSession.id < readingSession.id)),
    )
    .map(stopOf)
    .sort((one, other) => Date.parse(one) - Date.parse(other))
    .at(-1);
  return (
    before === undefined ||
    (household.finishes ?? []).some(
      (finish) =>
        finish.accountId === accountId &&
        finish.bookId === bookId &&
        isBefore(before, finish.finishedAt) &&
        !isBefore(stop, finish.finishedAt),
    )
  );
}

/** The words of the pages read, and of those named as missing, each with the average of a page read. */
function passageWordsOf(found: RecordedReadingSession): number {
  const { wordsRead = 0, pagesRead = 0, missingPages = [], missingBetweenPhotos = [] } = progressOf(found);
  const missing = missingPages.reduce((sum, { count }) => sum + count, missingBetweenPhotos.length);
  return pagesRead === 0 ? wordsRead : Math.round((wordsRead * (pagesRead + missing)) / pagesRead);
}

/** The statistics of each handed-in reading session of the account, in the order of their starts (STAT-004). */
function statisticsOverTime(household: Household, account: Account): ReadingSessionStatistics[] {
  const handedIn = handedInOf(household, account.id);
  const learned = learnedUpTo(
    handedIn.map(
      (found) =>
        withWordsOf(household, found) ?? { readingSession: found.readingSession, language: "", day: "" },
    ),
  );
  return handedIn
    .map((found, place) => ({ found, wordsLearned: learned[place] ?? 0 }))
    .slice(-MOST_SESSIONS_OVER_TIME)
    .flatMap(({ found, wordsLearned }) => {
      const { bookId } = found.readingSession;
      const book = household.books.find(({ id }) => id === bookId);
      return book === undefined
        ? []
        : [
            {
              bookId,
              day: dayOfRecorded(found),
              language: book.language,
              startsBook: startsBook(household, found),
              statistics: [
                ...statisticsOverTimeOf(factsOf(found), passageWordsOf(found)),
                ...(wordsLearned === 0 ? [] : [{ key: "words_learned", value: wordsLearned }]),
              ],
            },
          ];
    });
}

/** The last page of the bookmark of the reader in a book, or undefined. */
function bookmarkPage(household: Household, reader: Account, bookId: string): number | undefined {
  return bookmarksOf(household, reader).find((bookmark) => bookmark.bookId === bookId)?.lastPage;
}

/** The book of the reading session of the reader that started last, handed in or not (STAT-013). */
function bookReadLast(household: Household, reader: Account): ReadingOverview["bookReadLast"] {
  const last = household.readingSessions
    .filter((found) => found.accountId === reader.id)
    .map((found) => found.readingSession)
    .reduce<ReadingSession | undefined>(
      (latest, session) => (latest === undefined || isEarlier(latest, session) ? session : latest),
      undefined,
    );
  if (last === undefined) {
    return undefined;
  }
  const book = household.books.find(({ id }) => id === last.bookId);
  if (book === undefined) {
    return undefined;
  }
  const finished = finishedBooksOf(household, reader).some(({ bookId }) => bookId === book.id);
  const lastPage = finished ? undefined : bookmarkPage(household, reader, book.id);
  return { book, finished, ...(lastPage === undefined ? {} : { lastPage }) };
}

function readingOf(household: Household, reader: Account): ReadingOverview {
  const streak = streakOf(household, reader.id);
  const book = bookReadLast(household, reader);
  return {
    days: daysRead(household, reader.id),
    ...(streak === undefined ? {} : { streak }),
    ...(book === undefined ? {} : { bookReadLast: book }),
  };
}

/** The statistics of the reader, with the title of each book in them once (STAT-014). */
function statisticsOfReader(household: Household, reader: Account): ReaderStatisticsAnswer {
  const readingSessions = statisticsOverTime(household, reader);
  const ids = new Set(readingSessions.map(({ bookId }) => bookId));
  const bookTitles = household.books.filter(({ id }) => ids.has(id)).map(({ id, title }) => ({ bookId: id, title }));
  return { readingSessions, bookTitles };
}

export interface ReaderStatisticsAnswer {
  readonly readingSessions: ReadingSessionStatistics[];
  readonly bookTitles: TitleOfBook[];
}

const READING_SESSIONS_A_PAGE = 50;
const LAST_PAGE = 2_147_483_647;

function handedIn({ readingSession }: RecordedReadingSession): boolean {
  return readingSession.state === "completed";
}

/** What a handed-in reading session tells a parent beside its reading time, each left out where it has none. */
function toldOfHandedIn(household: Household, found: RecordedReadingSession): Statistic[] {
  const values: readonly (readonly [string, number | undefined])[] = [
    ["points", earnedOf(scoredOf(household, found))?.points],
    ["pages", progressOf(found).pagesRead],
    ["unknown_words", found.namedWords?.length],
  ];
  return [
    ...statisticsOverTimeOf(factsOf(found), passageWordsOf(found)).filter(({ key }) => key !== "reading_minutes"),
    ...values.flatMap(([key, value]) => (value === undefined ? [] : [{ key, value }])),
  ];
}

function listedOf(household: Household, book: Book, found: RecordedReadingSession): ReadingSessionOfReader {
  const { id, startedAt } = found.readingSession;
  const minutes = Math.floor(streakMilliseconds(factsOf(found)) / 60_000);
  return {
    id,
    book,
    day: dayOfRecorded(found),
    startedAt,
    handedIn: handedIn(found),
    statistics: [
      { key: "reading_minutes", value: minutes },
      ...(handedIn(found) ? toldOfHandedIn(household, found) : []),
    ],
  };
}

/** A reading session with its pages, and once handed in with its questions and score. */
function recordedOf(household: Household, found: RecordedReadingSession): ReadingSession {
  const quiz = handedIn(found) ? quizOf(scoredOf(household, found)) : {};
  const told: ReadingSession = { ...found.readingSession, ...progressOf(found), ...quiz };
  if (found.summaryAfterQuestions === true) {
    delete (told as { summaryFindings?: unknown }).summaryFindings;
  }
  return told;
}

/** A handed-in reading session of the reader as a parent is told it, or null where it is none. */
function inFullOf(
  household: Household,
  reader: Account,
  found: RecordedReadingSession | undefined,
): ReadingSessionInFullAnswer | null {
  const book = household.books.find(({ id }) => id === found?.readingSession.bookId);
  if (found?.accountId !== reader.id || !handedIn(found) || book === undefined) {
    return null;
  }
  const words = wordsOfSession(wordsOfAccount(household, reader.id), found.readingSession.id);
  return {
    ...recordedOf(household, found),
    book,
    day: dayOfRecorded(found),
    ...(words === undefined ? {} : { unknownWords: words }),
  };
}

/** The reading sessions of the account, the one that started last first. */
function newestFirst(household: Household, accountId: string): readonly RecordedReadingSession[] {
  return household.readingSessions
    .filter((found) => found.accountId === accountId)
    .sort((one, other) => (isEarlier(one.readingSession, other.readingSession) ? 1 : -1));
}

/** A page of the reading sessions of a reader, of one book where one is given (STAT-015). */
function sessionsOfReader(
  household: Household,
  reader: Account,
  page: number,
  bookId: string | undefined,
): ReadingSessionsOfReader {
  const all = newestFirst(household, reader.id).flatMap((found) => {
    const own = found.readingSession.bookId;
    const book = household.books.find(({ id }) => id === own);
    return book === undefined || (bookId !== undefined && own !== bookId) ? [] : [{ book, found }];
  });
  const end = page * READING_SESSIONS_A_PAGE;
  return {
    readingSessions: all
      .slice(end - READING_SESSIONS_A_PAGE, end)
      .map(({ book, found }) => listedOf(household, book, found)),
    more: all.length > end,
  };
}

function forFigures(found: RecordedReadingSession): ForFigures {
  const told = statisticsOverTimeOf(factsOf(found), passageWordsOf(found));
  const valueOf = (key: string): number | null => told.find((statistic) => statistic.key === key)?.value ?? null;
  const words = passageWordsOf(found);
  return {
    understanding: valueOf("understanding"),
    speed: valueOf("reading_speed"),
    unknownWords: words === 0 ? null : (found.namedWords?.length ?? null),
    words,
  };
}

function bookOfReader(household: Household, reader: Account, book: Book): BookOfReader {
  const finish = finishedBooksOf(household, reader).find(({ bookId }) => bookId === book.id);
  const all = handedInOf(household, reader.id);
  const own = all.filter((found) => found.readingSession.bookId === book.id);
  const finishes = (household.finishes ?? [])
    .filter((each) => each.accountId === reader.id && each.bookId === book.id)
    .map((each) => each.finishedAt)
    .sort((one, other) => Date.parse(one) - Date.parse(other));
  const latest =
    finish === undefined
      ? handedInSinceFinish(household, reader.id).filter((found) => found.readingSession.bookId === book.id)
      : lastReadingOf(own, finishes);
  const lastPage = finish === undefined ? bookmarkPage(household, reader, book.id) : undefined;
  const isUsual = (found: RecordedReadingSession): boolean =>
    found.readingSession.bookId !== book.id &&
    household.books.find(({ id }) => id === found.readingSession.bookId)?.language === book.language;
  return {
    book,
    ...(lastPage === undefined ? {} : { lastPage }),
    ...(finish === undefined ? {} : { finishedAt: finish.finishedAt }),
    statistics: statisticsOfReading(household, latest),
    figures: figuresOf(latest.map(forFigures)),
    usualFigures: usualFiguresOf(all.filter(isUsual).map(forFigures)),
  };
}

/** The books of a reader, the one read last first, then those without a reading session, added last first. */
function booksOfReader(household: Household, reader: Account, books: readonly Book[]): BookOfReader[] {
  const read = [...new Set(newestFirst(household, reader.id).map((found) => found.readingSession.bookId))];
  const addedLastFirst = [...books].reverse();
  return [
    ...read.flatMap((bookId) => books.find(({ id }) => id === bookId) ?? []),
    ...addedLastFirst.filter(({ id }) => !read.includes(id)),
  ].map((book) => bookOfReader(household, reader, book));
}

/** Where a stand-in keeps the household between two requests. */
export interface HouseholdStore {
  readonly read: () => Household;
  readonly write: (household: Household) => void;
}

/** What differs between the stand-ins. */
export interface CoreServerRules {
  /** The account that the credentials sign in, or null when the core server rejects them. */
  readonly accountOf: (credentials: Credentials) => Account | null;
  /** Whether the nth photo of a reading session, from 1, is cut off. */
  readonly isCutOff: (nth: number) => boolean;
  /** The pages that a new photo shows, or null for the page that every photo shows. */
  readonly pagesOfScan?: () => readonly ScannedPage[] | null;
  /** Whether the text of a new photo does not run on from the photo before. */
  readonly isJump?: () => boolean;
  /** Whether each summary is complete, so there is nothing to ask about. */
  readonly isSummaryComplete?: () => boolean;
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
  /** Only a parent may set them, and only for a reader. A value that is left out is cleared. */
  readonly setTier: (sender: Account | null, accountId: string, settings: TierSettings) => Outcome<Account>;
  readonly setAppLanguage: (sender: Account | null, accountId: string, body: AppLanguage) => Outcome<Account>;
  /** An account sets its own goals: at least one, each once, in the order of the skills. */
  readonly setGoals: (sender: Account | null, body: Goals) => Outcome<Account>;
  /** An account sets its own theme, one that it owns. A theme that is left out is cleared. */
  readonly setTheme: (sender: Account | null, body: ThemeChoice) => Outcome<Account>;
  /** The further themes of the sender, with its balance. */
  readonly listThemes: (sender: Account | null) => Outcome<ThemeList>;
  /** The sender buys a theme at the price that they confirmed, and is answered with the list. */
  readonly buyTheme: (sender: Account | null, purchase: ThemePurchase) => Outcome<ThemeList>;
  /** An account gets its own books. */
  readonly listBooks: (sender: Account | null) => Outcome<readonly Book[]>;
  /** The HTTP contract also takes a book whose cover the new one gets, which the browser app does not send. */
  readonly addBook: (sender: Account | null, book: NewBook & { readonly coverOfBook?: string }) => Outcome<Book>;
  /** Refused where more is read in the book than a deletion may take with it. */
  readonly deleteBook: (sender: Account | null, bookId: string) => Outcome<null>;
  readonly searchBooks: (sender: Account | null, search: BookSearch) => Outcome<CandidatePage>;
  /** The title, the author and the language that an LLM reads on a photo of a cover. */
  readonly recognisePhoto: (sender: Account | null, photo: BookPhoto) => Outcome<Recognition>;
  /** The title and the author that an LLM reads in a search text. */
  readonly recogniseText: (sender: Account | null, text: RecognitionText) => Outcome<Recognition>;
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
  /** The union of the recorded reading intervals and these. */
  readonly recordTimer: (
    sender: Account | null,
    readingSessionId: string,
    timer: { readonly intervals: readonly ReadingInterval[] },
  ) => Outcome<ReadingSession>;
  readonly submitSummary: (
    sender: Account | null,
    readingSessionId: string,
    summary: WithWordsBody<NewSummary>,
  ) => Outcome<ReadingSession>;
  readonly completeWithoutSummary: (
    sender: Account | null,
    readingSessionId: string,
    completion: WithWordsBody<Completion>,
  ) => Outcome<ReadingSession>;
  /** The underlined and the hard words of the pages of a reading session. */
  readonly suggestWords: (sender: Account | null, readingSessionId: string) => Outcome<WordSuggestions>;
  readonly listUnknownWords: (sender: Account | null, page?: number) => Outcome<UnknownWordPage>;
  readonly getReadingSession: (sender: Account | null, readingSessionId: string) => Outcome<ReadingSession>;
  /** The pages that a model reads on a photo. */
  readonly scanPages: (
    sender: Account | null,
    readingSessionId: string,
    scanId: string,
    photo: PagePhoto,
  ) => Outcome<Scan>;
  /** The pages of a photo are gone. The photo still counts. */
  readonly removeScan: (sender: Account | null, readingSessionId: string, scanId: string) => Outcome<null>;
  readonly finishBook: (sender: Account | null, bookId: string, finished: BookFinished) => Outcome<null>;
  /** The reading sessions of the sender that are not handed in, in the order in which they started. */
  readonly listUnfinishedReadingSessions: (sender: Account | null) => Outcome<readonly ReadingSession[]>;
  /** For each book of the sender, the reading session handed in last since its last finish. */
  readonly listBookmarks: (sender: Account | null) => Outcome<readonly Bookmark[]>;
  /** The statistics of the sender in a book since they last finished it. */
  readonly getBookProgress: (sender: Account | null, bookId: string) => Outcome<Statistic[]>;
  /** The books that the sender finished, the one finished last first. */
  readonly getBalance: (sender: Account | null) => Outcome<Balance>;
  /** The challenge of a day that was put into the household, where it is told. It makes no offer. */
  readonly askChallenge: (sender: Account | null, day: ChallengeDay) => Outcome<ChallengeOfDay>;
  readonly answerChallenge: (
    sender: Account | null,
    challengeId: string,
    answer: ChallengeAnswer,
  ) => Outcome<ChallengeOfDay>;
  readonly answerChallengeQuestion: (
    sender: Account | null,
    challengeId: string,
    questionId: string,
    answer: AnswerOfQuestion,
  ) => Outcome<ChallengeOfDay>;
  readonly listFinishedBooks: (sender: Account | null) => Outcome<readonly FinishedBook[]>;
  readonly getStatistics: (sender: Account | null) => Outcome<ReadingSessionStatistics[]>;
  readonly listDaysRead: (sender: Account | null) => Outcome<DayRead[]>;
  /** Only a parent may ask, and only about a reader (ACC-012). */
  readonly getReadingOfReader: (sender: Account | null, accountId: string) => Outcome<ReadingOverview>;
  readonly getStatisticsOfReader: (sender: Account | null, accountId: string) => Outcome<ReaderStatisticsAnswer>;
  readonly listReadingSessionsOfReader: (
    sender: Account | null,
    accountId: string,
    page: number,
    bookId?: string,
  ) => Outcome<ReadingSessionsOfReader>;
  readonly listBooksOfReader: (sender: Account | null, accountId: string) => Outcome<BookOfReader[]>;
  /** One handed-in reading session of a reader, with its book, day and unknown words (SES-021). It makes no question. */
  readonly getReadingSessionOfReader: (
    sender: Account | null,
    accountId: string,
    readingSessionId: string,
  ) => Outcome<ReadingSessionInFullAnswer>;
  /** What happened in a handed-in reading session with photographed pages. */
  readonly tellAgain: (sender: Account | null, readingSessionId: string, language: string) => Outcome<Retelling>;
  /** The reading session is gone, and its identifier starts no other. */
  readonly discardReadingSession: (sender: Account | null, readingSessionId: string) => Outcome<null>;
  /** Every photo of a handed-in reading session has its answer. */
  readonly requestAssessment: (
    sender: Account | null,
    readingSessionId: string,
    request: AssessmentRequest,
  ) => Outcome<null>;
  readonly answerQuestion: (
    sender: Account | null,
    readingSessionId: string,
    questionId: string,
    answer: AnswerOfQuestion,
  ) => Outcome<ReadingSession>;
  readonly stateReadingTime: (
    sender: Account | null,
    readingSessionId: string,
    stated: StatedReadingTime,
  ) => Outcome<ReadingSession>;
  /** The assessment worker answers: every reading session with complete pages gets its questions. */
  readonly assess: () => void;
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

// As the core server: a repeat at the same moment as a recorded stop is answered with the recorded
// state until the summary; after it, a stop is refused.
function stopAt(stoppedAt: string): Step {
  return (readingSession) => {
    if (readingSession.state === "completed") {
      return "reading_session_not_reading";
    }
    const intervals = recordedIntervals(readingSession);
    if (intervals.some((interval) => isSameMoment(stoppedAt, interval.stoppedAt))) {
      return readingSession;
    }
    const running = intervals.at(-1);
    if (readingSession.state !== "reading" || running === undefined) {
      return "reading_session_not_reading";
    }
    if (isBefore(stoppedAt, running.startedAt)) {
      // A stop from before the timer was started again is outdated, not wrong.
      return intervals.length > 1 && !isBefore(stoppedAt, readingSession.startedAt)
        ? "reading_session_not_reading"
        : "reading_session_stopped_before_start";
    }
    return withIntervals(readingSession, [...intervals.slice(0, -1), { ...running, stoppedAt }]);
  };
}

/**
 * A hand-in with the intervals that it carries: they are recorded first, and a running interval after one that
 * ended is left out (SES-018). A refusal of either stores nothing.
 */
function handingIn(intervals: readonly ReadingInterval[] | undefined, complete: Step): Step {
  return (readingSession) => {
    const timed =
      intervals === undefined || readingSession.state === "completed"
        ? readingSession
        : recordTimer(readingSession, intervals);
    return typeof timed === "string" ? timed : complete(endedTimer(timed));
  };
}

// As the core server: the text is stored without its surrounding white space. A reading session that was handed in
// without a summary takes one while no question of it has an answer (SES-022).
function summarize({ text, writtenAt }: NewSummary, isAnswered: boolean): Step {
  const trimmed = text.trim();
  return (readingSession) => {
    const isAddable = readingSession.state === "completed" && readingSession.summary === undefined && !isAnswered;
    if (readingSession.state === "awaiting_summary" || isAddable) {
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

  /** Take a challenge of the sender a step further, and answer with what is told of it. */
  function stepChallenge(
    sender: Account | null,
    challengeId: string,
    next: (held: HeldChallenge | undefined) => ChallengeStep,
  ): Outcome<ChallengeOfDay> {
    return asSignedIn(sender, (account) => {
      const challenges = store.read().challenges ?? [];
      const held = challenges.find((other) => other.accountId === account.id && other.challenge.id === challengeId);
      const outcome = next(held);
      if ("refused" in outcome) {
        return refused(outcome.refused);
      }
      const changed = outcome.held;
      if (changed !== undefined) {
        change((household) => ({
          ...household,
          challenges: challenges.map((other) => (other === held ? changed : other)),
        }));
      }
      return confirmed(outcome.told);
    });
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

  /**
   * Hand in, and record the unknown words of the first hand-in of a reading session with the goal vocabulary
   * (WORD-001, WORD-002).
   */
  function handIn(
    before: RecordedReadingSession | undefined,
    unknownWords: readonly NamedWord[] | undefined,
    handed: () => Outcome<ReadingSession>,
  ): Outcome<ReadingSession> {
    const outcome = handed();
    const found = before === undefined ? undefined : recorded(before.readingSession.id);
    if (
      outcome.kind === "confirmed" &&
      found !== undefined &&
      unknownWords !== undefined &&
      before !== undefined &&
      before.readingSession.state !== "completed" &&
      found.readingSession.goals?.includes("vocabulary") === true
    ) {
      record({ ...found, namedWords: keptWords(unknownWords) });
    }
    return outcome;
  }

  /** The reading session with its pages, and once handed in with its questions and score. */
  function readSession(sender: Account | null, readingSessionId: string): Outcome<ReadingSession> {
    const outcome = step(sender, readingSessionId, (readingSession) => readingSession);
    const found = recorded(readingSessionId);
    if (outcome.kind !== "confirmed" || found === undefined || sender === null) {
      return outcome;
    }
    return confirmed(recordedOf(store.read(), found));
  }

  function ownersOf(bookId: string): readonly string[] {
    const { bookOwners = [], accounts } = store.read();
    const own = bookOwners.filter((entry) => entry.bookId === bookId).map((entry) => entry.accountId);
    return own.length > 0 ? own : accounts.map((account) => account.id);
  }

  /** Whether the book exists and is one of the account. */
  function sees(account: Account, bookId: string): boolean {
    return store.read().books.some((book) => book.id === bookId) && ownersOf(bookId).includes(account.id);
  }

  /** A parent knows by its cover which book a reader reads. */
  function seesCover(account: Account, bookId: string): boolean {
    return currentOf(account).role === "parent" || sees(account, bookId);
  }

  /** Why the account may not start to read the book or finish it, or null where the book is its own. */
  function mayNotRead(account: Account, bookId: string): "book_unknown" | null {
    return sees(account, bookId) ? null : "book_unknown";
  }

  function deleteBook(account: Account, bookId: string): Outcome<null> {
    if (!sees(account, bookId)) {
      return refused("book_unknown");
    }
    const isMine = (accountId: string): boolean => accountId === account.id;
    const { readingSessions } = store.read();
    const doomed = readingSessions.filter(
      (found) => found.readingSession.bookId === bookId && isMine(found.accountId),
    );
    const handedIn = doomed.filter((found) => found.readingSession.state === "completed");
    const minutes = handedIn.reduce(
      (total, found) => total + (readingTimeOf({ ...factsOf(found), isUntold: false })?.minutes ?? 0),
      0,
    );
    if (handedIn.length > MOST_SESSIONS_DELETED || minutes > MOST_MINUTES_DELETED) {
      return refused("book_read_too_much");
    }
    // A word goes with its book. The question that another reading session asked stays with its sentence.
    const forgotten = (question: WordQuestion): WordQuestion => {
      if (question.bookId !== bookId) {
        return question;
      }
      const rest = { ...question };
      delete rest.word;
      delete rest.explanation;
      delete rest.bookId;
      return rest;
    };
    const kept = readingSessions
      .filter((found) => !doomed.includes(found))
      .map((found) =>
        found.wordQuestions === undefined || !isMine(found.accountId)
          ? found
          : { ...found, wordQuestions: found.wordQuestions.map(forgotten) },
      );
    const owners = ownersOf(bookId).filter((accountId) => accountId !== account.id);
    const isGone = owners.length === 0 && !kept.some((found) => found.readingSession.bookId === bookId);
    change((household) => ({
      ...household,
      books: household.books.filter((book) => !(isGone && book.id === bookId)),
      // A book that stays without owners gets an entry of nobody, so that it is not everyone's.
      bookOwners: [
        ...(household.bookOwners ?? []).filter((entry) => entry.bookId !== bookId),
        ...(isGone ? [] : owners.length > 0 ? owners : [""]).map((accountId) => ({ bookId, accountId })),
      ],
      readingSessions: kept,
      discarded: [...household.discarded, ...doomed.map((found) => found.readingSession.id)],
      finishes: (household.finishes ?? []).filter(
        (finish) => finish.bookId !== bookId || !(isGone || isMine(finish.accountId)),
      ),
    }));
    return confirmed(null);
  }

  /** The account with the book languages that it holds now. */
  function currentOf(account: Account): Account {
    return store.read().accounts.find((other) => other.id === account.id) ?? account;
  }

  /** Answer a parent about a reader. A reader is refused before any account is looked for (ACC-012). */
  function aboutReader<Data>(
    sender: Account | null,
    accountId: string,
    answer: (reader: Account) => Data,
  ): Outcome<Data> {
    return asSignedIn(sender, (account) => {
      if (account.role !== "parent") {
        return refused("not_a_parent");
      }
      const target = store.read().accounts.find((other) => other.id === accountId);
      if (target === undefined) {
        return refused("account_not_found");
      }
      return target.role === "reader" ? confirmed(answer(target)) : refused("account_not_a_reader");
    });
  }

  /** Keep the change that the signed-in account made to itself. */
  function ownChanged(changed: Account): Outcome<Account> {
    change((household) => ({
      ...household,
      signedIn: household.signedIn?.id === changed.id ? changed : household.signedIn,
      accounts: household.accounts.map((other) => (other.id === changed.id ? changed : other)),
    }));
    return confirmed(toldTo(changed, changed));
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
    getAccount: (sender) =>
      asSignedIn(sender, (account) => confirmed(toldTo(currentOf(account), currentOf(account)))),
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
        if (target.id !== account.id && target.role !== "reader") {
          return refused("account_not_a_reader");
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
        return confirmed(toldTo(account, changed));
      }),
    setAppLanguage: (sender, accountId, { appLanguage }) =>
      asSignedIn(sender, (account) => {
        if (account.id !== accountId && account.role !== "parent") {
          return refused("not_a_parent");
        }
        const target = store.read().accounts.find((other) => other.id === accountId);
        if (target === undefined) {
          return refused("account_not_found");
        }
        if (target.id !== account.id && target.role !== "reader") {
          return refused("account_not_a_reader");
        }
        const code = appLanguage === undefined ? null : languageCodeOf(appLanguage);
        if (appLanguage !== undefined && code === null) {
          return refused("language_malformed");
        }
        const changed = withAppLanguage(target, code);
        change((household) => ({
          ...household,
          signedIn: household.signedIn?.id === accountId ? changed : household.signedIn,
          accounts: household.accounts.map((other) => (other.id === accountId ? changed : other)),
        }));
        return confirmed(toldTo(account, changed));
      }),
    setGoals: (sender, { goals }) =>
      asSignedIn(sender, (account) => {
        const chosen = skillsOf(goals);
        return chosen.length === 0 ? refused("goals_empty") : ownChanged({ ...currentOf(account), goals: chosen });
      }),
    setTheme: (sender, { theme }) =>
      asSignedIn(sender, (account) => {
        const household = store.read();
        const isChoosable =
          theme === undefined || isOwned(theme, boughtBy(household, account.id), reachedBy(household, account.id));
        return isChoosable ? ownChanged(withTheme(currentOf(account), theme)) : refused("theme_not_owned");
      }),
    listThemes: (sender) => asSignedIn(sender, (account) => confirmed(themesOf(store.read(), account.id))),
    buyTheme: (sender, { theme, price }) =>
      asSignedIn(sender, (account) => {
        const household = store.read();
        const code = purchaseRefusal(
          theme,
          price,
          boughtBy(household, account.id),
          reachedBy(household, account.id),
          balanceOf(household, account.id),
        );
        if (code !== null) {
          return refused(code);
        }
        change((held) => ({
          ...held,
          purchases: [...(held.purchases ?? []), { accountId: account.id, theme, price }],
        }));
        return confirmed(themesOf(store.read(), account.id));
      }),
    setTier: (sender, accountId, settings) =>
      asSignedIn(sender, (account) => {
        if (account.role !== "parent") {
          return refused("not_a_parent");
        }
        const target = store.read().accounts.find((other) => other.id === accountId);
        if (target === undefined) {
          return refused("account_not_found");
        }
        if (target.role !== "reader") {
          return refused("account_not_a_reader");
        }
        const changed = withTier(target, settings);
        if (typeof changed === "string") {
          return refused(changed);
        }
        change((household) => ({
          ...household,
          accounts: household.accounts.map((other) => (other.id === accountId ? changed : other)),
        }));
        return confirmed(changed);
      }),
    listBooks: (sender) =>
      asSignedIn(sender, (account) =>
        confirmed(store.read().books.filter((book) => sees(account, book.id))),
      ),
    deleteBook: (sender, bookId) => asSignedIn(sender, (account) => deleteBook(currentOf(account), bookId)),
    addBook: (sender, newBook) =>
      asSignedIn(sender, (account) => {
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
        const { books, booksAdded = books.length, bookOwners = [] } = store.read();
        // A cover that is not to be had leaves the book without one. That of a book counts before one of the catalogue.
        const { coverOfBook, coverId } = newBook;
        const hasCover =
          coverOfBook === undefined
            ? coverId !== undefined && knowsCover(coverId)
            : sees(account, coverOfBook) && books.some((other) => other.id === coverOfBook && other.hasCover);
        const book: Book = {
          id: bookIdOf(booksAdded + 1),
          title,
          language,
          ...(author === "" ? {} : { author }),
          ...(pageCount === undefined ? {} : { pageCount }),
          hasCover,
        };
        change((household) => ({
          ...household,
          books: [...household.books, book],
          booksAdded: booksAdded + 1,
          bookOwners: [...bookOwners, { bookId: book.id, accountId: account.id }],
        }));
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
    // The order of the refusals is that of recognise_book_photo in server/api: the bound of the body first, then the sign-in.
    recognisePhoto: (sender, { photo, mediaType }) => {
      if (photo.length + mediaType.length > BODY_MAX_LENGTH) {
        return refused("book_photo_too_large");
      }
      return asSignedIn(sender, () => {
        if (!PHOTO_MEDIA_TYPES.includes(mediaType) || photo.length % BASE64_BLOCK !== 0 || !BASE64.test(photo)) {
          return refused("book_photo_malformed");
        }
        if (decodedSize(photo) > PHOTO_MAX_BYTES) {
          return refused("book_photo_too_large");
        }
        return isKnownFormat(photo) ? confirmed(PHOTOGRAPHED) : refused("book_photo_malformed");
      });
    },
    // The text has the bounds of a search.
    recogniseText: (sender, { text }) =>
      asSignedIn(sender, () => {
        const search = text.trim();
        if (search === "") {
          return refused("book_search_blank");
        }
        if (lengthOf(search) > SEARCH_MAX_LENGTH) {
          return refused("book_search_too_long");
        }
        return search.toLowerCase() === OUTAGE_RECOGNITION
          ? refused("book_recognition_unavailable")
          : recognitionOfText(search);
      }),
    getBookCover: (sender, bookId) =>
      asSignedIn(sender, (account) =>
        seesCover(account, bookId) && store.read().books.some((book) => book.id === bookId && book.hasCover)
          ? confirmed(coverBytes())
          : refused("book_cover_unknown"),
      ),
    getCatalogueCover: (sender, coverId) =>
      asSignedIn(sender, () => (knowsCover(coverId) ? confirmed(coverBytes()) : refused("book_cover_unknown"))),
    startReadingSession: (sender, readingSessionId, start) =>
      asSignedIn(sender, (account) => {
        if (store.read().discarded.includes(readingSessionId)) {
          return refused("reading_session_discarded");
        }
        const refusal = mayNotRead(account, start.bookId);
        const found = recorded(readingSessionId);
        if (found !== undefined) {
          // The identifier is taken: a repeat gets the recorded state, another start a conflict.
          const { readingSession } = found;
          const isRepeat =
            found.accountId === account.id &&
            readingSession.bookId === start.bookId &&
            isSameMoment(start.startedAt, readingSession.startedAt);
          // A repeat is answered also in a book that is no longer the account's own: the fact stays.
          return isRepeat ? confirmed(readingSession) : refused(refusal ?? "reading_session_conflict");
        }
        if (refusal !== null) {
          return refused(refusal);
        }
        // The goals of the first start stay. A start without goals records none.
        const { goals = [], ...rest } = start;
        const chosen = skillsOf(goals);
        const { startedAt } = start;
        const readingSession: ReadingSession = {
          ...rest,
          // The moment is kept in UTC, and the day is the date where the reader is (SES-015).
          startedAt: startedAt.endsWith("Z") ? startedAt : new Date(startedAt).toISOString(),
          ...(chosen.length === 0 ? {} : { goals: [...chosen] }),
          id: readingSessionId,
          state: "reading",
        };
        record({ accountId: account.id, day: startedAt.slice(0, 10), readingSession });
        return confirmed(readingSession);
      }),
    stopReading: (sender, readingSessionId, { stoppedAt }) => step(sender, readingSessionId, stopAt(stoppedAt)),
    recordTimer: (sender, readingSessionId, { intervals }) =>
      step(sender, readingSessionId, (readingSession) => recordTimer(readingSession, intervals)),
    submitSummary: (sender, readingSessionId, { unknownWords, intervals, ...summary }) => {
      const before = recorded(readingSessionId);
      const isAnswered =
        before !== undefined && askedOf(before).some(({ chosenOption }) => chosenOption !== undefined);
      const outcome = handIn(before, unknownWords, () =>
        step(sender, readingSessionId, handingIn(intervals, summarize(summary, isAnswered))),
      );
      const found = recorded(readingSessionId);
      // The assessment was made without this summary, so it tells nothing of it.
      const isLate = before?.readingSession.state === "completed" && before.questions !== undefined;
      if (outcome.kind === "confirmed" && found !== undefined && isLate && before.readingSession.summary === undefined) {
        record({ ...found, summaryAfterQuestions: true });
      }
      return outcome;
    },
    completeWithoutSummary: (sender, readingSessionId, { completedAt, unknownWords, intervals }) => {
      const before = recorded(readingSessionId);
      const outcome = handIn(before, unknownWords, () =>
        step(
          sender,
          readingSessionId,
          handingIn(intervals, (readingSession) => {
            if (readingSession.state !== "awaiting_summary") {
              // A summary that followed took the place of the hand-in without one.
              return readingSession.summary === undefined && isSameMoment(completedAt, before?.completedAt)
                ? readingSession
                : "reading_session_not_awaiting_summary";
            }
            return readingSession.stoppedAt !== undefined && isBefore(completedAt, readingSession.stoppedAt)
              ? "reading_session_completed_before_stop"
              : { ...readingSession, state: "completed" };
          }),
        ),
      );
      const found = recorded(readingSessionId);
      if (outcome.kind === "confirmed" && found !== undefined && before?.readingSession.state !== "completed") {
        record({ ...found, completedAt });
      }
      return outcome;
    },
    getReadingSession: (sender, readingSessionId) => readSession(sender, readingSessionId),
    requestAssessment: (sender, readingSessionId, { language }) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        if (languageCodeOf(language) === null) {
          return refused("language_malformed");
        }
        if (found.readingSession.state !== "completed") {
          return refused("reading_session_not_completed");
        }
        const questions = rules.isSummaryComplete?.() === true ? [] : found.questions;
        record({
          ...found,
          pagesComplete: true,
          ...(questions === undefined ? {} : { questions }),
          ...(questions?.length === 0 ? { inferentialQuestions: [], wordQuestions: [] } : {}),
        });
        return confirmed(null);
      }),
    answerQuestion: (sender, readingSessionId, questionId, { option }) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        const question = askedOf(found).find((other) => other.id === questionId);
        if (question === undefined) {
          return refused("question_unknown");
        }
        if (question.chosenOption !== undefined && question.chosenOption !== option) {
          return refused("question_answered");
        }
        const answered = <Asked extends Question>(questions: readonly Asked[] = []): readonly Asked[] =>
          questions.map((other) => (other === question ? { ...other, chosenOption: option } : other));
        record({
          ...found,
          questions: answered(found.questions),
          inferentialQuestions: answered(found.inferentialQuestions),
          wordQuestions: answered(found.wordQuestions),
        });
        return readSession(sender, readingSessionId);
      }),
    stateReadingTime: (sender, readingSessionId, { minutes }) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        if (found.readingSession.state !== "completed") {
          return refused("reading_session_not_completed");
        }
        if (minutes > Math.floor(timerMilliseconds(found.readingSession) / 60_000)) {
          return refused("reading_time_too_long");
        }
        record({ ...found, statedMinutes: minutes });
        return readSession(sender, readingSessionId);
      }),
    // The order of the refusals is that of server/api and then of server/application.
    scanPages: (sender, readingSessionId, scanId, { photo, mediaType, retakeOf }) => {
      if (photo.length + mediaType.length > BODY_MAX_LENGTH) {
        return refused("page_photo_too_large");
      }
      return asSignedIn(sender, (account) => {
        if (!PHOTO_MEDIA_TYPES.includes(mediaType) || photo.length % BASE64_BLOCK !== 0 || !BASE64.test(photo)) {
          return refused("page_photo_malformed");
        }
        if (decodedSize(photo) > PHOTO_MAX_BYTES) {
          return refused("page_photo_too_large");
        }
        if (!isKnownFormat(photo)) {
          return refused("page_photo_malformed");
        }
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        const scans = found.scans ?? {};
        const before = scans[scanId];
        if (before !== undefined) {
          return confirmed({ pages: [...before] });
        }
        if (store.read().readingSessions.some((other) => other.scans?.[scanId] !== undefined)) {
          return refused("scan_conflict");
        }
        // No reading interval has ended (SCAN-003).
        if (recordedIntervals(found.readingSession).every(({ stoppedAt }) => stoppedAt === undefined)) {
          return refused("reading_session_not_stopped");
        }
        if (Object.keys(scans).length >= SCAN_LIMIT) {
          return refused("scans_too_many");
        }
        const isCutOff = rules.isCutOff(Object.keys(scans).length + 1);
        const { cutOff = [], jumps = [], retakes = {} } = found;
        const pages = rules.pagesOfScan?.() ?? SCANNED;
        const isJump = rules.isJump?.() ?? false;
        record({
          ...found,
          scans: { ...scans, [scanId]: pages },
          cutOff: isCutOff ? [...cutOff, scanId] : cutOff,
          ...(isJump ? { jumps: [...jumps, scanId] } : {}),
          retakes: retakeOf === undefined ? retakes : { ...retakes, [scanId]: retakeOf },
        });
        return confirmed({ pages: [...pages] });
      });
    },
    removeScan: (sender, readingSessionId, scanId) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        const scans = found.scans ?? {};
        if (scans[scanId] !== undefined) {
          record({ ...found, scans: { ...scans, [scanId]: [] } });
          return confirmed(null);
        }
        if (store.read().readingSessions.some((other) => other.scans?.[scanId] !== undefined)) {
          return refused("scan_conflict");
        }
        // The photo may still arrive: a recorded scan without pages keeps them out.
        record({ ...found, scans: { ...scans, [scanId]: [] } });
        return confirmed(null);
      }),
    finishBook: (sender, bookId, { finishedAt }) =>
      asSignedIn(sender, (account) => {
        const refusal = mayNotRead(account, bookId);
        if (refusal !== null) {
          return refused(refusal);
        }
        change((household) => ({
          ...household,
          finishes: [...(household.finishes ?? []), { accountId: account.id, bookId, finishedAt }],
        }));
        return confirmed(null);
      }),
    listBookmarks: (sender) =>
      asSignedIn(sender, (account) => confirmed(bookmarksOf(store.read(), currentOf(account)))),
    getBalance: (sender) =>
      asSignedIn(sender, (account) => {
        const streak = streakOf(store.read(), account.id);
        const points = balanceOf(store.read(), account.id);
        return confirmed(streak === undefined ? { points } : { points, streak });
      }),
    askChallenge: (sender, day) =>
      asSignedIn(sender, (account) => confirmed(challengeOfDay(store.read().challenges ?? [], account.id, day))),
    answerChallenge: (sender, challengeId, answer) =>
      stepChallenge(sender, challengeId, (held) => answeredChallenge(held, answer)),
    answerChallengeQuestion: (sender, challengeId, questionId, answer) =>
      stepChallenge(sender, challengeId, (held) => answeredQuestion(held, questionId, answer)),
    listFinishedBooks: (sender) =>
      asSignedIn(sender, (account) => confirmed(finishedBooksOf(store.read(), currentOf(account)))),
    getStatistics: (sender) =>
      asSignedIn(sender, (account) => confirmed(statisticsOverTime(store.read(), currentOf(account)))),
    listDaysRead: (sender) => asSignedIn(sender, (account) => confirmed(daysRead(store.read(), account.id))),
    getReadingOfReader: (sender, accountId) =>
      aboutReader(sender, accountId, (reader) => readingOf(store.read(), reader)),
    getStatisticsOfReader: (sender, accountId) =>
      aboutReader(sender, accountId, (reader) => statisticsOfReader(store.read(), reader)),
    listReadingSessionsOfReader: (sender, accountId, page, bookId) => {
      const told = aboutReader(sender, accountId, (reader) => reader);
      if (told.kind !== "confirmed") {
        return told;
      }
      const isPage = Number.isInteger(page) && page >= 1 && page <= LAST_PAGE;
      return isPage
        ? confirmed(sessionsOfReader(store.read(), told.data, page, bookId))
        : refused("request_malformed");
    },
    getReadingSessionOfReader: (sender, accountId, readingSessionId) => {
      const told = aboutReader(sender, accountId, (reader) => reader);
      if (told.kind !== "confirmed") {
        return told;
      }
      const inFull = inFullOf(store.read(), told.data, recorded(readingSessionId));
      return inFull === null ? refused("reading_session_unknown") : confirmed(inFull);
    },
    listBooksOfReader: (sender, accountId) =>
      aboutReader(sender, accountId, (reader) =>
        booksOfReader(
          store.read(),
          reader,
          store.read().books.filter((book) => sees(reader, book.id)),
        ),
      ),
    suggestWords: (sender, readingSessionId) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        // Without the goal and without text the core server asks no model (WORD-006).
        if (found.readingSession.goals?.includes("vocabulary") !== true || !hasPages(found)) {
          return confirmed({ underlined: [], suggested: [] });
        }
        const learned = new Set(
          collectionOf(wordsOfAccount(store.read(), account.id), 1)
            .words.filter((word) => word.learned)
            .map((word) => wordKey(word.text)),
        );
        return confirmed({
          underlined: [...UNDERLINED],
          suggested: HARD.filter((word) => !learned.has(wordKey(word))),
        });
      }),
    listUnknownWords: (sender, page = 1) =>
      asSignedIn(sender, (account) =>
        page >= 1
          ? confirmed(collectionOf(wordsOfAccount(store.read(), account.id), page))
          : refused("request_malformed"),
      ),
    getBookProgress: (sender, bookId) =>
      asSignedIn(sender, (account) =>
        sees(account, bookId)
          ? confirmed(bookProgressOf(store.read(), currentOf(account), bookId))
          : refused("book_unknown"),
      ),
    tellAgain: (sender, readingSessionId, language) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        if (found?.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        if (languageCodeOf(language) === null) {
          return refused("language_malformed");
        }
        if (found.readingSession.state !== "completed") {
          return refused("reading_session_not_completed");
        }
        return confirmed(hasPages(found) ? { language, text: RETELLING } : { language });
      }),
    listUnfinishedReadingSessions: (sender) =>
      asSignedIn(sender, (account) =>
        confirmed(
          store
            .read()
            .readingSessions.filter(
              ({ accountId, readingSession }) => accountId === account.id && readingSession.state !== "completed",
            )
            .map(({ readingSession }) => readingSession)
            .sort((one, other) => Date.parse(one.startedAt) - Date.parse(other.startedAt)),
        ),
      ),
    discardReadingSession: (sender, readingSessionId) =>
      asSignedIn(sender, (account) => {
        const found = recorded(readingSessionId);
        // A reading session of another account is unknown to this one.
        if (found !== undefined && found.accountId !== account.id) {
          return refused("reading_session_unknown");
        }
        if (found?.readingSession.state === "completed") {
          return refused("reading_session_completed");
        }
        change((household) => ({
          ...household,
          readingSessions: household.readingSessions.filter((other) => other.readingSession.id !== readingSessionId),
          discarded: [...household.discarded.filter((id) => id !== readingSessionId), readingSessionId],
        }));
        return confirmed(null);
      }),
    assess: () => {
      change((household) => ({
        ...household,
        readingSessions: household.readingSessions.map((other) =>
          other.pagesComplete === true && other.questions === undefined ? assessed(household, other) : other,
        ),
      }));
    },
  };
}
