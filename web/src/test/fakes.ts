// Stand-ins for what main.tsx passes to the logic. Time passes and tasks run
// only when a test says so.
import type {
  Account,
  AccountApi,
  Answer,
  BalanceApi,
  Book,
  BookApi,
  BookmarkApi,
  BookProgressApi,
  BrowserHistory,
  Challenge,
  ChallengeApi,
  Clock,
  CoverApi,
  CoverPixels,
  CoverStore,
  FinishedBooksApi,
  HistoryEntry,
  Covers,
  KeyValueStorage,
  Photo,
  PhotoPart,
  PhotoScaler,
  PhotoStore,
  ReadingSessionReads,
  ReadingSessionWrites,
  RejectionCode,
  ScanApi,
  ScannedPage,
  ThemeApi,
  StatisticsApi,
  HouseholdReadingApi,
  WordsApi,
  Recognition,
  Scheduler,
  SearchRequest,
  StoredPhoto,
  UnfinishedReadingSessionApi,
  UuidSource,
} from "../logic/ports";
import { isCodeOf, type CodeOf, type SessionOperation } from "../logic/ports";
import { base64Of } from "../logic/base64";
import { languageCodeOf } from "../logic/languages";
import type { Recognition as ContractRecognition } from "../api/generated/client.schemas";
import {
  bookIdOf,
  createCoreServer,
  EMPTY_HOUSEHOLD,
  type Household,
  type Outcome,
} from "../mock/core-server";

export interface FakeStorage extends KeyValueStorage {
  /** Make every later write fail, as a browser does when its storage is full. */
  refuseWrites: () => void;
}

export function fakeStorage(): FakeStorage {
  const items = new Map<string, string>();
  let refusing = false;
  return {
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => {
      if (refusing) {
        throw new Error("The storage is full.");
      }
      items.set(key, value);
    },
    removeItem: (key) => {
      items.delete(key);
    },
    refuseWrites: () => {
      refusing = true;
    },
  };
}

export interface FakePhotoStore extends PhotoStore {
  /** The records that the store holds, by their identifier. */
  readonly records: ReadonlyMap<string, StoredPhoto>;
}

/** A store of photos that outlives the page, as the database of a browser does. */
export function fakePhotoStore(): FakePhotoStore {
  const records = new Map<string, StoredPhoto>();
  return {
    records,
    put: async (record) => {
      records.set(record.id, record);
      return Promise.resolve();
    },
    delete: async (id) => {
      records.delete(id);
      return Promise.resolve();
    },
    all: async () => Promise.resolve([...records.values()]),
  };
}

export interface FakeCoverStore extends CoverStore {
  /** The covers that the store holds, by the identifier of their book. */
  readonly covers: ReadonlyMap<string, Blob>;
  /** From now on the browser has no store for covers. */
  readonly switchOff: () => void;
}

/** A store of covers that outlives the page, as the caches of a browser do. */
export function fakeCoverStore(): FakeCoverStore {
  const covers = new Map<string, Blob>();
  let on = true;
  return {
    covers,
    switchOff: () => {
      on = false;
    },
    kept: async () => Promise.resolve(on ? [...covers.keys()] : null),
    put: async (bookId, cover) => {
      covers.set(bookId, cover);
      return Promise.resolve();
    },
    remove: async (bookId) => {
      covers.delete(bookId);
      return Promise.resolve();
    },
  };
}

export interface FakeCoverPixels extends CoverPixels {
  /** The addresses that were asked for, in order. */
  readonly asked: readonly string[];
  /** The picture at the address has these pixels, or does not load with null. */
  readonly show: (url: string, pixels: Uint8ClampedArray | null) => void;
  /** Keep every picture back until `resume`, as a slow network does. */
  readonly pause: () => void;
  readonly resume: () => void;
}

/** The pictures of a device. One that no test gave does not load. */
export function fakeCoverPixels(): FakeCoverPixels {
  const pictures = new Map<string, Uint8ClampedArray | null>();
  const asked: string[] = [];
  let paused: Promise<void> = Promise.resolve();
  let resume = (): void => undefined;
  return {
    asked,
    show: (url, pixels) => {
      pictures.set(url, pixels);
    },
    pause: () => {
      paused = new Promise((resolve) => {
        resume = resolve;
      });
    },
    resume: () => {
      resume();
      paused = Promise.resolve();
    },
    of: async (url) => {
      asked.push(url);
      await paused;
      return pictures.get(url) ?? null;
    },
  };
}

export interface FakeClock extends Clock {
  advance: (milliseconds: number) => void;
}

export const CLOCK_START = "2026-03-14T16:00:00.000Z";

export function fakeClock(): FakeClock {
  let current = Date.parse(CLOCK_START);
  return {
    now: () => current,
    advance: (milliseconds) => {
      current += milliseconds;
    },
  };
}

export interface FakeScheduler extends Scheduler {
  /** The delays of the tasks that wait, in the order in which they were scheduled. */
  delays: () => readonly number[];
  /** Run the task that was scheduled first, as if its delay had passed. */
  runNext: () => void;
}

export function fakeScheduler(): FakeScheduler {
  let waiting: { readonly task: () => void; readonly delay: number }[] = [];
  return {
    schedule: (task, delay) => {
      const entry = { task, delay };
      waiting.push(entry);
      return () => {
        waiting = waiting.filter((other) => other !== entry);
      };
    },
    delays: () => waiting.map((entry) => entry.delay),
    runNext: () => {
      const [first, ...rest] = waiting;
      waiting = rest;
      first?.task();
    },
  };
}

/** The identifier that a fake source gives at its nth call. */
export function fakeUuid(nth: number): string {
  return `00000000-0000-4000-8000-${String(nth).padStart(12, "0")}`;
}

export function fakeUuidSource(): UuidSource {
  let count = 0;
  return () => {
    count += 1;
    return fakeUuid(count);
  };
}

export const PASSWORD = "correct horse battery staple";

export type WriteKind = "start" | "stop" | "timer" | "summary" | "finish" | "discard";

/** One photo of pages that reached the core server. */
export interface ReceivedScan {
  readonly readingSessionId: string;
  readonly scanId: string;
  readonly retakeOf?: string;
}

/** One write that the core server recorded, with the account whose sign-in the request carried. */
export interface ReceivedWrite {
  readonly account: string;
  readonly kind: WriteKind;
  readonly readingSessionId: string;
  readonly content: unknown;
}

/** Where the app finds a cover, in the fake core server. */
export const fakeCovers: Covers = {
  ofBook: (bookId) => `/api/books/${bookId}/cover`,
  ofCandidate: (coverId) => `/api/catalogue-covers/${coverId}`,
};

/** The identifier that the fake core server gives the nth book of the household. */
export const fakeBookId = bookIdOf;

/** The score that the fake core server gives every summary. */

/** The device scales a photo to a JPEG. The fake keeps what it was given and answers with the start of a JPEG. */
export interface FakePhotoScaler extends PhotoScaler {
  /** The images that were given, in order. */
  readonly scaled: readonly Blob[];
  /** The part that was asked of each of them, undefined for a whole image. */
  readonly parts: readonly (PhotoPart | undefined)[];
}

const JPEG_START = [0xff, 0xd8, 0xff, 0xe0];

/** An image of any type but "image/*" cannot be read, as an image that the browser cannot decode. */
export function fakePhotoScaler(): FakePhotoScaler {
  const scaled: Blob[] = [];
  const parts: (PhotoPart | undefined)[] = [];
  return {
    scaled,
    parts,
    scale: async (image, part) => {
      scaled.push(image);
      parts.push(part);
      return Promise.resolve(
        image.type.startsWith("image/") ? { bytes: new Uint8Array(JPEG_START), mediaType: "image/jpeg" } : null,
      );
    },
  };
}

function recognitionOf(read: ContractRecognition): Recognition {
  const language = read.language === undefined ? null : languageCodeOf(read.language);
  return {
    ...(read.title === undefined ? {} : { title: read.title }),
    ...(read.author === undefined ? {} : { author: read.author }),
    ...(read.isbn === undefined ? {} : { isbn: read.isbn }),
    ...(language === null ? {} : { language }),
  };
}

export interface FakeCoreServer
  extends
    AccountApi,
    ReadingSessionWrites,
    BookApi,
    CoverApi,
    ReadingSessionReads,
    UnfinishedReadingSessionApi,
    BookmarkApi,
    BookProgressApi,
    FinishedBooksApi,
    BalanceApi,
    ChallengeApi,
    ThemeApi,
    StatisticsApi,
    HouseholdReadingApi,
    ScanApi,
    WordsApi {
  /** Make a book that of this account alone, and add the account to the household where it is missing. */
  giveBook: (bookId: string, account: Account) => void;
  /** Give the account points beside those that it earned. */
  givePoints: (account: Account, points: number) => void;
  /** Let the account own a theme, as if it had bought it for nothing. */
  giveTheme: (account: Account, theme: string) => void;
  /** Put a challenge into the household for the account, with its questions, as if the core server had offered it. */
  offerChallenge: (account: Account, challenge: Challenge) => void;
  /** Make every recorded reading session one without a day, as one that was stored before days were. */
  loseDays: () => void;
  /** The retellings that were asked for, as "reading session language". */
  readonly retellingsAsked: readonly string[];
  /** Answer each retelling as not written yet, as unavailable, or again as the core server would. */
  setRetellings: (answer: "awaited" | "unavailable" | "written") => void;
  readonly received: readonly ReceivedWrite[];
  /** The photos of pages that reached the core server, in the order of their arrival. */
  readonly scans: readonly ReceivedScan[];
  rejectNextScan: (code: RejectionCode) => void;
  /** The next photo shows these pages, which the fake keeps no record of. */
  nextScanReads: (pages: readonly ScannedPage[]) => void;
  /** The next photo is cut off, so the core server names it to take again. */
  cutOffNextScan: () => void;
  /** The next photo shows the page with this number, which the fake records. */
  nextScanShows: (page: number) => void;
  /** The next photo shows a page without a number, whose text does or does not run on from the photo before. */
  nextScanHasNoNumber: (text: "runsOn" | "jumps") => void;
  /** The books of the household, in the order in which they were added. */
  readonly books: readonly Book[];
  /** The texts of the searches that reached the core server, in the order of their arrival. */
  readonly searches: readonly string[];
  /** The searches that reached the core server, as they were asked. */
  readonly searchRequests: readonly SearchRequest[];
  /** The photos that reached the core server, in the order of their arrival. */
  readonly recognisedPhotos: readonly Photo[];
  /** The texts that reached the core server to be split, in the order of their arrival. */
  readonly recognisedTexts: readonly string[];
  goDown: () => void;
  comeUp: () => void;
  /** Keep every answer back until `resume`, as a slow network does. */
  pause: () => void;
  resume: () => void;
  /** End the sign-in that the browser holds, as the core server does after 90 days. */
  endSignIn: () => void;
  /** Hold the sign-in of an account, as after a sign-in in another tab or an earlier visit. */
  holdSignIn: (account: Account) => void;
  rejectNext: (kind: WriteKind, code: RejectionCode) => void;
  /** Answer the next write of the kind with a fault of its own, as `internal_error`. */
  failNext: (kind: WriteKind) => void;
  /** Lose a reading session, as after a restore of an earlier backup. */
  loseReadingSession: (readingSessionId: string) => void;
  /** Lose the stop of a reading session and what followed it. */
  loseStop: (readingSessionId: string) => void;
  /** Lose the books of the household. */
  loseBooks: () => void;
  /** Never answer a write or a photo of this reading session. */
  leaveUnanswered: (readingSessionId: string) => void;
  rejectNextBook: (code: RejectionCode) => void;
  /** Refuse the next change of book languages with the code, as the core server does for a list outside its bounds. */
  rejectNextBookLanguages: (code: RejectionCode) => void;
  /** Refuse the next change of a tier with the code. */
  rejectNextTier: (code: RejectionCode) => void;
  /** Refuse the next change of an app language with the code. */
  rejectNextAppLanguage: (code: RejectionCode) => void;
  /** Refuse the next change of goals with the code. */
  rejectNextGoals: (code: RejectionCode) => void;
  /** Keep back the assessments not given yet, as an assessment worker that has not answered. */
  withholdAssessments: () => void;
  /** Give every summary its assessment, as the assessment worker does when it answers. */
  assess: () => void;
  /** Take every later summary for complete, so there is nothing to ask about. */
  completeSummaries: () => void;
}

function answerOf<Data>(outcome: Outcome<Data>): Answer<Data> {
  if (outcome.kind === "confirmed") {
    return outcome;
  }
  return outcome.code === "not_signed_in" ? { kind: "notSignedIn" } : { kind: "rejected", code: outcome.code };
}

/** The answer as the API module gives it: a code that the operation does not have is outside the contract. */
function answerToSession<Name extends SessionOperation, Data>(
  operation: Name,
  answer: Answer<Data>,
): Answer<Data, CodeOf<Name>> {
  if (answer.kind !== "rejected") {
    return answer;
  }
  const { code } = answer;
  return isCodeOf(operation, code) ? { kind: "rejected", code } : { kind: "failed" };
}

function recognised(answered: Answer<ContractRecognition>): Answer<Recognition> {
  return answered.kind === "confirmed" ? { kind: "confirmed", data: recognitionOf(answered.data) } : answered;
}

/**
 * The core server of src/mock/core-server.ts and the sign-in cookie of the
 * browser, in memory. A request carries the sign-in that the browser holds at
 * the moment the request leaves.
 */
export function fakeCoreServer(
  accounts: readonly Account[],
  householdBooks: readonly Book[] = [],
): FakeCoreServer {
  let household: Household = { ...EMPTY_HOUSEHOLD, accounts, books: householdBooks };
  let nextScanIsCutOff = false;
  let nextScanPage: ScannedPage | null = null;
  let nextScanJumps = false;
  const core = createCoreServer(
    {
      read: () => household,
      write: (next) => {
        household = next;
      },
    },
    {
      isSummaryComplete: () => isSummaryComplete,
      accountOf: (credentials) =>
        credentials.password === PASSWORD
          ? (accounts.find((candidate) => candidate.name === credentials.name) ?? null)
          : null,
      isCutOff: () => {
        const isCutOff = nextScanIsCutOff;
        nextScanIsCutOff = false;
        return isCutOff;
      },
      pagesOfScan: () => {
        const page = nextScanPage;
        nextScanPage = null;
        return page === null ? null : [page];
      },
      isJump: () => {
        const isJump = nextScanJumps;
        nextScanJumps = false;
        return isJump;
      },
    },
  );
  const received: ReceivedWrite[] = [];
  const retellingsAsked: string[] = [];
  let retellingAnswer: "awaited" | "unavailable" | "written" = "written";
  const scans: ReceivedScan[] = [];
  let scanRejection: RejectionCode | null = null;
  let scanReading: readonly ScannedPage[] | null = null;
  const searches: string[] = [];
  const searchRequests: SearchRequest[] = [];
  const recognisedPhotos: Photo[] = [];
  const recognisedTexts: string[] = [];
  const rejections = new Map<WriteKind, RejectionCode>();
  const failures = new Set<WriteKind>();
  const unanswered = new Set<string>();
  let bookRejection: RejectionCode | null = null;
  let bookLanguagesRejection: RejectionCode | null = null;
  let tierRejection: RejectionCode | null = null;
  let appLanguageRejection: RejectionCode | null = null;
  let goalsRejection: RejectionCode | null = null;
  let assessing = true;
  let isSummaryComplete = false;
  let reachable = true;
  let paused: Promise<void> = Promise.resolve();
  let resume = (): void => undefined;

  async function answer<Data>(handle: (sender: Account | null) => Outcome<Data>): Promise<Answer<Data>> {
    // A request reaches the core server or fails at the moment it leaves.
    const arrives = reachable;
    const sender = core.signedIn();
    await paused;
    return arrives ? answerOf(handle(sender)) : { kind: "unreachable" };
  }

  /** The rejection that a test asked for, once the request carries a sign-in. */
  function injected<Data>(
    sender: Account | null,
    take: () => RejectionCode | null,
    handle: (sender: Account | null) => Outcome<Data>,
  ): Outcome<Data> {
    const code = sender === null ? null : take();
    return code === null ? handle(sender) : { kind: "refused", code };
  }

  function takeRejection(kind: WriteKind): () => RejectionCode | null {
    return () => {
      const code = rejections.get(kind) ?? null;
      rejections.delete(kind);
      return code;
    };
  }

  async function write<Content>(
    kind: WriteKind,
    readingSessionId: string,
    content: Content,
    handle: (sender: Account | null, readingSessionId: string, content: Content) => Outcome<unknown>,
  ): Promise<Answer<unknown>> {
    if (unanswered.has(readingSessionId)) {
      return { kind: "unreachable" };
    }
    if (failures.delete(kind)) {
      return { kind: "failed" };
    }
    return answer((sender) => {
      const outcome = injected(sender, takeRejection(kind), (account) => handle(account, readingSessionId, content));
      if (outcome.kind === "confirmed" && sender !== null) {
        received.push({ account: sender.name, kind, readingSessionId, content });
      }
      return outcome;
    });
  }

  return {
    received,
    scans,
    rejectNextScan: (code) => {
      scanRejection = code;
    },
    nextScanReads: (pages) => {
      scanReading = pages;
    },
    cutOffNextScan: () => {
      nextScanIsCutOff = true;
    },
    nextScanShows: (page) => {
      nextScanPage = { number: page, words: 11 };
    },
    nextScanHasNoNumber: (text) => {
      nextScanPage = { words: 11 };
      nextScanJumps = text === "jumps";
    },
    scanPages: async (readingSessionId, scanId, photo, takenAt, retakeOf) => {
      scans.push({ readingSessionId, scanId, ...(retakeOf === undefined ? {} : { retakeOf }) });
      if (scanReading !== null) {
        const pages = scanReading;
        scanReading = null;
        return { kind: "confirmed", data: { pages } };
      }
      if (unanswered.has(readingSessionId)) {
        return { kind: "unreachable" };
      }
      const scanned = await answer((sender) =>
        injected(
          sender,
          () => {
            const code = scanRejection;
            scanRejection = null;
            return code;
          },
          (account) =>
            core.scanPages(account, readingSessionId, scanId, {
              photo: base64Of(photo.bytes),
              mediaType: photo.mediaType,
              takenAt,
              ...(retakeOf === undefined ? {} : { retakeOf }),
            }),
        ),
      );
      return answerToSession("scanPages", scanned);
    },
    removeScan: async (readingSessionId, scanId) => {
      const removed = answerToSession(
        "removeScan",
        await answer((sender) => core.removeScan(sender, readingSessionId, scanId)),
      );
      return removed.kind === "confirmed" ? { kind: "confirmed", data: undefined } : removed;
    },
    finishBook: async (bookId, finished) =>
      answerToSession("finishBook", await write("finish", bookId, finished, core.finishBook)),
    searches,
    searchRequests,
    recognisedPhotos,
    recognisedTexts,
    get books() {
      return household.books;
    },
    listBooks: async () => answer(core.listBooks),
    getBookCover: async (bookId) => {
      const cover = await answer((sender) => core.getBookCover(sender, bookId));
      return cover.kind === "confirmed" ? { kind: "confirmed", data: new Blob([Uint8Array.from(cover.data)]) } : cover;
    },
    deleteBook: async (bookId) => {
      const deleted = await answer((sender) => core.deleteBook(sender, bookId));
      return deleted.kind === "confirmed" ? { kind: "confirmed", data: undefined } : deleted;
    },
    addBook: async (newBook) =>
      answer((sender) =>
        injected(
          sender,
          () => {
            const code = bookRejection;
            bookRejection = null;
            return code;
          },
          (account) => core.addBook(account, newBook),
        ),
      ),
    searchBooks: async (search) =>
      answer((sender) => {
        searches.push(search.text);
        searchRequests.push(search);
        return core.searchBooks(sender, search);
      }),
    recognisePhoto: async (photo) => {
      recognisedPhotos.push(photo);
      return recognised(
        await answer((sender) =>
          core.recognisePhoto(sender, { photo: base64Of(photo.bytes), mediaType: photo.mediaType }),
        ),
      );
    },
    recogniseText: async (text) => {
      recognisedTexts.push(text);
      return recognised(await answer((sender) => core.recogniseText(sender, { text })));
    },
    getReadingSession: async (readingSessionId) =>
      answer((sender) => {
        if (assessing) {
          core.assess();
        }
        return core.getReadingSession(sender, readingSessionId);
      }),
    requestAssessment: async (readingSessionId, request) => {
      if (unanswered.has(readingSessionId)) {
        return { kind: "unreachable" };
      }
      const told = answerToSession(
        "requestAssessment",
        await answer((sender) => core.requestAssessment(sender, readingSessionId, { ...request })),
      );
      return told.kind === "confirmed" ? { kind: "confirmed", data: undefined } : told;
    },
    answerQuestion: async (readingSessionId, questionId, chosen) => {
      if (unanswered.has(readingSessionId)) {
        return { kind: "unreachable" };
      }
      return answerToSession(
        "answerQuestion",
        await answer((sender) => core.answerQuestion(sender, readingSessionId, questionId, { ...chosen })),
      );
    },
    stateReadingTime: async (readingSessionId, stated) => {
      if (unanswered.has(readingSessionId)) {
        return { kind: "unreachable" };
      }
      return answerToSession(
        "stateReadingTime",
        await answer((sender) => core.stateReadingTime(sender, readingSessionId, { ...stated })),
      );
    },
    listUnfinishedReadingSessions: async () => answer(core.listUnfinishedReadingSessions),
    listBookmarks: async () => answer(core.listBookmarks),
    listFinishedBooks: async () => answer(core.listFinishedBooks),
    getBalance: async () => answer(core.getBalance),
    askChallenge: async (day) => answer((sender) => core.askChallenge(sender, { day })),
    answerChallenge: async (challengeId, chosen) =>
      answer((sender) => core.answerChallenge(sender, challengeId, { ...chosen })),
    answerChallengeQuestion: async (challengeId, questionId, chosen) =>
      answer((sender) => core.answerChallengeQuestion(sender, challengeId, questionId, { ...chosen })),
    listThemes: async () => answer(core.listThemes),
    buyTheme: async (theme, price) => answer((sender) => core.buyTheme(sender, { theme, price })),
    giveBook: (bookId, account) => {
      const { accounts, bookOwners = [] } = household;
      household = {
        ...household,
        accounts: accounts.some((other) => other.id === account.id) ? accounts : [...accounts, account],
        bookOwners: [...bookOwners.filter((entry) => entry.bookId !== bookId), { bookId, accountId: account.id }],
      };
    },
    givePoints: (account, points) => {
      household = { ...household, gifts: [...(household.gifts ?? []), { accountId: account.id, points }] };
    },
    giveTheme: (account, theme) => {
      const purchase = { accountId: account.id, theme, price: 0 };
      household = { ...household, purchases: [...(household.purchases ?? []), purchase] };
    },
    offerChallenge: (account, challenge) => {
      const challenges = [...(household.challenges ?? []), { accountId: account.id, challenge }];
      household = { ...household, challenges };
    },
    getStatistics: async () => answer(core.getStatistics),
    listDaysRead: async () => answer(core.listDaysRead),
    getReadingOfReader: async (readerId) => answer((sender) => core.getReadingOfReader(sender, readerId)),
    getStatisticsOfReader: async (readerId) => {
      const told = await answer((sender) => core.getStatisticsOfReader(sender, readerId));
      if (told.kind !== "confirmed") {
        return told;
      }
      const { readingSessions, bookTitles } = told.data;
      const titles = new Map(bookTitles.map(({ bookId, title }) => [bookId, title]));
      return { kind: "confirmed", data: { sessions: readingSessions, titles } };
    },
    listReadingSessionsOfReader: async (readerId, page, bookId) =>
      answer((sender) => core.listReadingSessionsOfReader(sender, readerId, page, bookId)),
    listBooksOfReader: async (readerId) => answer((sender) => core.listBooksOfReader(sender, readerId)),
    getReadingSessionOfReader: async (readerId, readingSessionId) =>
      answer((sender) => core.getReadingSessionOfReader(sender, readerId, readingSessionId)),
    suggestWords: async (readingSessionId) => answer((sender) => core.suggestWords(sender, readingSessionId)),
    listUnknownWords: async (page) => answer((sender) => core.listUnknownWords(sender, page)),
    loseDays: () => {
      const readingSessions = household.readingSessions.map(({ accountId, readingSession, ...rest }) => {
        const held = { ...rest, accountId, readingSession };
        delete (held as { day?: string }).day;
        return held;
      });
      household = { ...household, readingSessions };
    },
    getBookProgress: async (bookId) => answer((sender) => core.getBookProgress(sender, bookId)),
    retellingsAsked,
    setRetellings: (next) => {
      retellingAnswer = next;
    },
    tellAgain: async (readingSessionId, language) => {
      retellingsAsked.push(`${readingSessionId} ${language}`);
      const told = await answer((sender) => core.tellAgain(sender, readingSessionId, language));
      if (told.kind !== "confirmed" || retellingAnswer === "written") {
        return told;
      }
      // The API module takes a core server that cannot write as one that failed.
      return retellingAnswer === "awaited" ? { kind: "confirmed", data: { language } } : { kind: "failed" };
    },
    discardReadingSession: async (readingSessionId) =>
      answerToSession(
        "discardReadingSession",
        await write("discard", readingSessionId, null, core.discardReadingSession),
      ),
    signIn: async (credentials) => answer(() => core.signIn(credentials)),
    signOut: async () => answer(core.signOut),
    getAccount: async () => answer(core.getAccount),
    listAccounts: async () => answer(core.listAccounts),
    setBookLanguages: async (accountId, bookLanguages) =>
      answer((sender) =>
        injected(
          sender,
          () => {
            const code = bookLanguagesRejection;
            bookLanguagesRejection = null;
            return code;
          },
          (account) => core.setBookLanguages(account, accountId, { bookLanguages: [...bookLanguages] }),
        ),
      ),
    setAppLanguage: async (accountId, appLanguage) =>
      answer((sender) =>
        injected(
          sender,
          () => {
            const code = appLanguageRejection;
            appLanguageRejection = null;
            return code;
          },
          (account) => core.setAppLanguage(account, accountId, appLanguage === null ? {} : { appLanguage }),
        ),
      ),
    setGoals: async (goals) =>
      answer((sender) =>
        injected(
          sender,
          () => {
            const code = goalsRejection;
            goalsRejection = null;
            return code;
          },
          (account) => core.setGoals(account, { goals: [...goals] }),
        ),
      ),
    setTheme: async (theme) =>
      answer((sender) => core.setTheme(sender, theme === null ? {} : { theme })),
    setTier: async (accountId, settings) =>
      answer((sender) =>
        injected(
          sender,
          () => {
            const code = tierRejection;
            tierRejection = null;
            return code;
          },
          (account) => core.setTier(account, accountId, settings),
        ),
      ),
    // It counts as a "summary" write: both hand in the reading session.
    completeWithoutSummary: async (readingSessionId, completion) =>
      answerToSession(
        "completeWithoutSummary",
        await write("summary", readingSessionId, completion, core.completeWithoutSummary),
      ),
    startReadingSession: async (readingSessionId, start) =>
      answerToSession(
        "startReadingSession",
        await write("start", readingSessionId, start, (sender, id, { goals, ...content }) =>
          core.startReadingSession(sender, id, { ...content, ...(goals === undefined ? {} : { goals: [...goals] }) }),
        ),
      ),
    stopReading: async (readingSessionId, stop) =>
      answerToSession("stopReading", await write("stop", readingSessionId, stop, core.stopReading)),
    recordTimer: async (readingSessionId, intervals) =>
      answerToSession("recordTimer", await write("timer", readingSessionId, { intervals }, core.recordTimer)),
    submitSummary: async (readingSessionId, summary) =>
      answerToSession("submitSummary", await write("summary", readingSessionId, summary, core.submitSummary)),
    failNext: (kind) => {
      failures.add(kind);
    },
    loseReadingSession: (readingSessionId) => {
      const readingSessions = household.readingSessions.filter((held) => held.readingSession.id !== readingSessionId);
      household = { ...household, readingSessions };
    },
    loseStop: (readingSessionId) => {
      const readingSessions = household.readingSessions.map((held) => {
        const { id, bookId, startedAt, goals } = held.readingSession;
        const started = { id, bookId, startedAt, ...(goals === undefined ? {} : { goals }) };
        return id === readingSessionId
          ? { ...held, readingSession: { ...started, state: "reading" as const } }
          : held;
      });
      household = { ...household, readingSessions };
    },
    loseBooks: () => {
      household = { ...household, books: [] };
    },
    leaveUnanswered: (readingSessionId) => {
      unanswered.add(readingSessionId);
    },
    goDown: () => {
      reachable = false;
    },
    comeUp: () => {
      reachable = true;
    },
    pause: () => {
      paused = new Promise((resolve) => {
        resume = resolve;
      });
    },
    resume: () => {
      resume();
      paused = Promise.resolve();
    },
    endSignIn: () => {
      core.holdSignIn(null);
    },
    holdSignIn: (account) => {
      core.holdSignIn(account);
    },
    rejectNext: (kind, code) => {
      rejections.set(kind, code);
    },
    rejectNextBook: (code) => {
      bookRejection = code;
    },
    rejectNextBookLanguages: (code) => {
      bookLanguagesRejection = code;
    },
    rejectNextTier: (code) => {
      tierRejection = code;
    },
    rejectNextAppLanguage: (code) => {
      appLanguageRejection = code;
    },
    rejectNextGoals: (code) => {
      goalsRejection = code;
    },
    withholdAssessments: () => {
      assessing = false;
    },
    assess: () => {
      assessing = true;
    },
    completeSummaries: () => {
      isSummaryComplete = true;
    },
  };
}

/** A photo of pages, as a device gives it. */
export function pagePhoto(): File {
  return new File([new Uint8Array(JPEG_START)], "page.jpg", { type: "image/jpeg" });
}

/** Let every answer that a fake has given reach the code that waits for it. */
export async function settled(): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, 0);
  });
}

export interface FakeHistory extends BrowserHistory {
  /** The entries, the oldest first. */
  readonly entries: () => readonly HistoryEntry[];
  /** The place of the current entry among them. */
  readonly current: () => number;
  /** Change the current entry, as the browser does for a page that the app did not write. */
  readonly replaceCurrent: (entry: HistoryEntry) => void;
  /** Tell this function after each move, as the browser tells the app with its popstate event. It returns a function that stops. */
  readonly onMove: (listener: () => void) => () => void;
  /** Wait until the moves that were asked for have arrived. */
  readonly moved: () => Promise<void>;
  /** Open a path as a person does who types an address: one entry, not written by the app. */
  readonly visit: (path: string) => void;
}

/** The history of a browser that starts on a path that the app did not write. A move arrives after the call that asked for it. */
export function fakeHistory(path: string): FakeHistory {
  let entries: HistoryEntry[] = [{ path, depth: null }];
  let current = 0;
  const listeners = new Set<() => void>();
  let moves: Promise<void> = Promise.resolve();
  return {
    entry: () => entries[current] ?? { path: "/", depth: null },
    push: (next, depth) => {
      entries = [...entries.slice(0, current + 1), { path: next, depth }];
      current += 1;
    },
    replace: (next, depth) => {
      entries = entries.map((entry, place) => (place === current ? { path: next, depth } : entry));
    },
    go: (delta) => {
      moves = moves.then(() => {
        current = Math.min(Math.max(current + delta, 0), entries.length - 1);
        listeners.forEach((listener) => {
          listener();
        });
      });
    },
    entries: () => entries,
    current: () => current,
    replaceCurrent: (entry) => {
      entries = entries.map((other, place) => (place === current ? entry : other));
    },
    onMove: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    moved: async () => moves,
    visit: (next) => {
      entries = [{ path: next, depth: null }];
      current = 0;
    },
  };
}
