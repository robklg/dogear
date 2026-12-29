// The only module that calls the generated client. It turns HTTP answers into
// values that the logic understands.
import * as v from "valibot";

import { errorName, faultOf, reportFault } from "../logic/faults";
import { isLanguageCode, type LanguageCode } from "../logic/languages";
import {
  isCodeOf,
  isRejectionCode,
  type Account,
  type AccountBalance,
  type Answer,
  type Book,
  type Bookmark,
  type Retelling,
  type CandidatePage,
  type ChallengeOfDay,
  type CodeOf,
  type DayRead,
  type FinishedBook,
  type NamedWord,
  type ReadingInterval,
  type UnknownWordPage,
  type WordSuggestions,
  type Operation,
  type Photo,
  type ReaderStatistics,
  type ReadingOverview,
  type BookOfReader,
  type ReadingSessionInFull,
  type ReadingSessionsOfReader,
  type ReadingSessionStatistics,
  type Recognition,
  type RejectionCode,
  type ScannedPages,
  type SearchRequest,
  type SessionOperation,
  type Statistic,
  type ThemeList,
} from "../logic/ports";
import { base64Of } from "../logic/base64";
import type { Skill } from "../logic/skills";
import type { Theme } from "../logic/themes";
import { isRecord, isString } from "../logic/shape";
import * as client from "./generated/client";
import type {
  Answer as AnswerOfQuestion,
  AssessmentRequest,
  BookFinished,
  ChallengeAnswer,
  StatedReadingTime,
  Completion,
  Credentials,
  NewBook,
  NewSummary,
  ReadingSession,
  ReadingStart,
  ReadingStop,
  TierSettings,
} from "./generated/client.schemas";
import * as contract from "./generated/validators";
import { withOffset } from "./moment";

export type { Account, Answer, Book, Candidate, ProblemCode, RejectionCode } from "../logic/ports";
export type {
  Credentials,
  NewBook,
  NewSummary,
  ReadingSession,
  ReadingStart,
  ReadingStop,
  Summary,
} from "./generated/client.schemas";

// The generated types promise the statuses and shapes of the contract. The
// network does not, so an answer is read as a number and unknown data.
interface HttpAnswer {
  readonly status: number;
  readonly data: unknown;
}

const unreachable = { kind: "unreachable" } as const;
const failed = { kind: "failed" } as const;

// Whether data from the network has the shape that the HTTP contract promises
// for an operation. The validator is generated from the contract, and the
// compiler compares what it lets through with the type that a function returns.
function shaped<Schema extends v.GenericSchema>(
  validator: Schema,
): (data: unknown) => data is v.InferOutput<Schema> {
  return (data): data is v.InferOutput<Schema> => v.is(validator, data);
}

// The contract holds the language of a book as a string, and the core server
// holds the bound. A code that is no code of ISO 639-1 is outside the contract.
const languageCode = v.custom<LanguageCode>(isLanguageCode);

const accountEntries = contract.GetAccountResponse.pipe[0].entries;
const accountSchema = v.object({
  ...accountEntries,
  bookLanguages: v.array(languageCode),
  appLanguage: v.exactOptional(languageCode),
});
const bookEntries = contract.AddBookResponse.pipe[0].entries;
const bookSchema = v.object({ ...bookEntries, language: languageCode });
const candidatesOfContract = contract.SearchBooksResponse.pipe[0].entries.candidates;
const candidateEntries = candidatesOfContract.pipe[0].item.pipe[0].entries;
const candidateSchema = v.object({ ...candidateEntries, language: v.exactOptional(languageCode) });
// The bound of the list is the one of the contract.
const candidatesSchema = v.pipe(v.array(candidateSchema), v.maxLength(candidatesOfContract.pipe[1].requirement));

// What the LLM read. The contract promises a title or an ISBN, and the language is a code of ISO 639-1.
const recognitionSchema = v.pipe(
  v.object({ ...contract.RecogniseTextResponse.pipe[0].entries, language: v.exactOptional(languageCode) }),
  v.check(({ title, isbn }) => title !== undefined || isbn !== undefined),
);

const statisticsOfContract = contract.GetStatisticsResponse.pipe[0].entries.readingSessions;
const sessionStatisticsSchema = v.object({
  ...statisticsOfContract.pipe[0].item.pipe[0].entries,
  language: languageCode,
});
// The bound of the list is the one of the contract.
const statisticsSchema = v.object({
  readingSessions: v.pipe(v.array(sessionStatisticsSchema), v.maxLength(statisticsOfContract.pipe[1].requirement)),
});

const readingEntries = contract.GetReadingOfReaderResponse.pipe[0].entries;
const readingOverviewSchema = v.object({
  ...readingEntries,
  bookReadLast: v.exactOptional(
    v.object({ ...readingEntries.bookReadLast.wrapped.pipe[0].entries, book: bookSchema }),
  ),
});
const readerStatisticsSchema = v.object({
  ...statisticsSchema.entries,
  bookTitles: contract.GetStatisticsOfReaderResponse.pipe[0].entries.bookTitles,
});

const readingSessionsEntries = contract.ListReadingSessionsOfReaderResponse.pipe[0].entries;
const listedSessions = readingSessionsEntries.readingSessions;
const readingSessionsOfReaderSchema = v.object({
  ...readingSessionsEntries,
  // The bound of the list is the one of the contract.
  readingSessions: v.pipe(
    v.array(v.object({ ...listedSessions.pipe[0].item.pipe[0].entries, book: bookSchema })),
    v.maxLength(listedSessions.pipe[1].requirement),
  ),
});
const booksOfReaderOfContract = contract.ListBooksOfReaderResponse.pipe[0].entries.books;
const booksOfReaderSchema = v.object({
  books: v.array(v.object({ ...booksOfReaderOfContract.pipe[0].item.pipe[0].entries, book: bookSchema })),
});

// The answer to a parent always holds the book and the day, which the schema of a reading session leaves optional.
const sessionOfReaderEntries = contract.GetReadingSessionOfReaderResponse.pipe[0].entries;
const sessionOfReaderSchema = v.object({
  ...sessionOfReaderEntries,
  book: bookSchema,
  day: sessionOfReaderEntries.day.wrapped,
});

/** Each start with the offset of the device at that moment, which tells the core server its day (SES-015). */
function withOffsets(intervals: readonly ReadingInterval[]): ReadingInterval[] {
  return intervals.map((interval) => ({ ...interval, startedAt: atDevice(interval.startedAt) }));
}

function atDevice(moment: string): string {
  return withOffset(moment, -new Date(moment).getTimezoneOffset());
}

function isNoContent(data: unknown): data is undefined {
  return data === undefined;
}

const REQUEST_TIMEOUT_MILLISECONDS = 10_000;
// The core server may take 10 seconds to ask the catalogue, and adds the book
// with its cover only then.
const CATALOGUE_TIMEOUT_MILLISECONDS = 15_000;
// The core server gives an LLM 20 seconds to read a photo and 8 to read a text,
// so the browser waits a little longer than each.
const PHOTO_TIMEOUT_MILLISECONDS = 25_000;
const TEXT_TIMEOUT_MILLISECONDS = 12_000;
// The core server gives the worker 50 seconds to read the pages on a photo, and then twice 8 to check page breaks.
const PAGE_TIMEOUT_MILLISECONDS = 70_000;
// The core server gives the assessment worker 45 seconds to write a retelling.
const RETELLING_TIMEOUT_MILLISECONDS = 50_000;
// The core server gives the assessment worker 15 seconds to suggest hard words.
const SUGGESTION_TIMEOUT_MILLISECONDS = 20_000;
// A removal waits for page breaks too.
const REMOVAL_TIMEOUT_MILLISECONDS = 26_000;

// A request without an answer after this time counts as unanswered, so the
// request behind it does not wait for as long as the browser keeps trying.
function inTime(milliseconds = REQUEST_TIMEOUT_MILLISECONDS): RequestInit {
  return { signal: AbortSignal.timeout(milliseconds) };
}

/** What the answer to a write must hold. The logic uses nothing else of it. */
export type WrittenReadingSession = Pick<ReadingSession, "id">;

// A write is confirmed by the identifier alone, so an open tab keeps working
// when a later contract gives a reading session a shape that this code does not know.
function names(readingSessionId: string): (data: unknown) => data is WrittenReadingSession {
  return (data): data is WrittenReadingSession => isRecord(data) && data["id"] === readingSessionId;
}

// What a request throws when the core server gave no answer in time, the
// network failed or the body is not JSON.
const NO_ANSWER: readonly string[] = ["TypeError", "SyntaxError", "TimeoutError", "AbortError"];

// An answer that the HTTP contract does not describe is a fault. It settles
// nothing, so a write stays on the device and is repeated.
function outsideContract(operation: Operation, status: number): Answer<never, never> {
  reportFault({ kind: "outsideContract", operation, status });
  return failed;
}

const NAMED_OUTAGES: readonly string[] = [
  "book_catalogue_unavailable",
  "book_recognition_unavailable",
  "page_reading_unavailable",
];

function refusalOf<Code extends RejectionCode>(
  operation: Operation,
  answer: HttpAnswer,
  isCode: (code: unknown) => code is Code,
): Answer<never, Code> {
  const { status } = answer;
  const code = isRecord(answer.data) ? answer.data["code"] : undefined;
  // The failures that the core server names: the catalogue or a model does not answer.
  const isNamedOutage = status === 503 && isString(code) && NAMED_OUTAGES.includes(code);
  if (status >= 500 && !isNamedOutage) {
    // The core server gives a code with each failure. A gateway without a core server behind it gives none.
    return isString(code) ? failed : unreachable;
  }
  if (status >= 400 && code === "not_signed_in") {
    return { kind: "notSignedIn" };
  }
  if (status >= 400 && isCode(code)) {
    return { kind: "rejected", code };
  }
  const outside = outsideContract(operation, status);
  // A refusal without a code comes from something before the core server, such as a proxy.
  return status >= 400 && !isString(code) ? unreachable : outside;
}

async function answerTo<Data>(
  operation: Operation,
  send: () => Promise<HttpAnswer>,
  confirmedStatus: number,
  isData: (data: unknown) => data is Data,
): Promise<Answer<Data>> {
  return ask(operation, send, confirmedStatus, isData, isRejectionCode);
}

// The answer to an operation of a reading session. A code that refuses other
// operations settles nothing here.
async function answerToSession<Name extends Operation & SessionOperation, Data>(
  operation: Name,
  send: () => Promise<HttpAnswer>,
  confirmedStatus: number,
  isData: (data: unknown) => data is Data,
): Promise<Answer<Data, CodeOf<Name>>> {
  return ask(operation, send, confirmedStatus, isData, (code): code is CodeOf<Name> => isCodeOf(operation, code));
}

async function ask<Data, Code extends RejectionCode>(
  operation: Operation,
  send: () => Promise<HttpAnswer>,
  confirmedStatus: number,
  isData: (data: unknown) => data is Data,
  isCode: (code: unknown) => code is Code,
): Promise<Answer<Data, Code>> {
  let answer: HttpAnswer;
  try {
    // The request is made here, so that no function of this module throws.
    answer = await send();
  } catch (error) {
    if (!NO_ANSWER.includes(errorName(error))) {
      // A defect of this app. The logic goes on as after an outage.
      reportFault(faultOf(error));
    }
    return unreachable;
  }
  if (answer.status !== confirmedStatus) {
    return refusalOf(operation, answer, isCode);
  }
  return isData(answer.data)
    ? { kind: "confirmed", data: answer.data }
    : outsideContract(operation, answer.status);
}

export async function signIn(credentials: Credentials): Promise<Answer<Account>> {
  return answerTo("signIn", async () => client.signIn(credentials, inTime()), 200, shaped(accountSchema));
}

export async function signOut(): Promise<Answer<undefined>> {
  return answerTo("signOut", async () => client.signOut(inTime()), 204, isNoContent);
}

export async function getAccount(): Promise<Answer<Account>> {
  return answerTo("getAccount", async () => client.getAccount(inTime()), 200, shaped(accountSchema));
}

/** The accounts of the household, ordered by name. Only a parent may ask. */
export async function listAccounts(): Promise<Answer<readonly Account[]>> {
  const answer = await answerTo(
    "listAccounts",
    async () => client.listAccounts(inTime()),
    200,
    shaped(v.object({ accounts: v.array(accountSchema) })),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.accounts } : answer;
}

/** Replace the book languages of an account. An account sets its own, and a parent those of every account. */
export async function setBookLanguages(
  accountId: string,
  bookLanguages: readonly LanguageCode[],
): Promise<Answer<Account>> {
  return answerTo(
    "setBookLanguages",
    async () => client.setBookLanguages(accountId, { bookLanguages: [...bookLanguages] }, inTime()),
    200,
    shaped(accountSchema),
  );
}

/** Replace the app language of an account, or clear it with null. */
export async function setAppLanguage(accountId: string, appLanguage: LanguageCode | null): Promise<Answer<Account>> {
  return answerTo(
    "setAppLanguage",
    async () => client.setAppLanguage(accountId, appLanguage === null ? {} : { appLanguage }, inTime()),
    200,
    shaped(accountSchema),
  );
}

/** Replace the goals of the account that is signed in. */
export async function setGoals(goals: readonly Skill[]): Promise<Answer<Account>> {
  return answerTo(
    "setGoals",
    async () => client.setGoals({ goals: [...goals] }, inTime()),
    200,
    shaped(accountSchema),
  );
}

/** Replace the theme of the account that is signed in, or clear it with null. */
export async function setTheme(theme: Theme | null): Promise<Answer<Account>> {
  return answerTo(
    "setTheme",
    async () => client.setTheme(theme === null ? {} : { theme }, inTime()),
    200,
    shaped(accountSchema),
  );
}

/** The further themes of the account that is signed in, with its balance. */
export async function listThemes(): Promise<Answer<ThemeList>> {
  return answerTo("listThemes", async () => client.listThemes(inTime()), 200, shaped(contract.ListThemesResponse));
}

/** Buy a theme at the price that the person confirmed. */
export async function buyTheme(theme: Theme, price: number): Promise<Answer<ThemeList>> {
  return answerTo(
    "buyTheme",
    async () => client.buyTheme({ theme, price }, inTime()),
    200,
    shaped(contract.BuyThemeResponse),
  );
}

/** Replace the birth date and the given tier of a reader. Only a parent may. */
export async function setTier(accountId: string, settings: TierSettings): Promise<Answer<Account>> {
  return answerTo(
    "setTier",
    async () => client.setTier(accountId, settings, inTime()),
    200,
    shaped(accountSchema),
  );
}

/** The books of the household, in the order in which they were added. */
export async function listBooks(): Promise<Answer<readonly Book[]>> {
  const answer = await answerTo(
    "listBooks",
    async () => client.listBooks(inTime()),
    200,
    shaped(v.object({ books: v.array(bookSchema) })),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.books } : answer;
}

/** Delete a book with what the account read in it. The core server refuses where that is much. */
export async function deleteBook(bookId: string): Promise<Answer<undefined>> {
  return answerTo("deleteBook", async () => client.deleteBook(bookId, inTime()), 204, isNoContent);
}

export async function addBook(book: NewBook): Promise<Answer<Book>> {
  return answerTo(
    "addBook",
    async () => client.addBook(book, inTime(CATALOGUE_TIMEOUT_MILLISECONDS)),
    201,
    shaped(bookSchema),
  );
}

/** One page of the candidates of the catalogue for a title, an author or an ISBN, the best match first. */
export async function searchBooks({ text, language, author, page }: SearchRequest): Promise<Answer<CandidatePage>> {
  const answer = await answerTo(
    "searchBooks",
    async () =>
      client.searchBooks(
        {
          text,
          ...(language === undefined ? {} : { language }),
          ...(author === undefined ? {} : { author }),
          page,
        },
        inTime(CATALOGUE_TIMEOUT_MILLISECONDS),
      ),
    200,
    shaped(v.object({ candidates: candidatesSchema, more: contract.SearchBooksResponse.pipe[0].entries.more })),
  );
  return answer.kind === "confirmed"
    ? { kind: "confirmed", data: { candidates: answer.data.candidates, more: answer.data.more } }
    : answer;
}

/** What an LLM reads on a photo of a cover. The core server keeps nothing of the photo. */
export async function recognisePhoto({ bytes, mediaType }: Photo): Promise<Answer<Recognition>> {
  return answerTo(
    "recognisePhoto",
    async () => client.recogniseBookPhoto({ photo: base64Of(bytes), mediaType }, inTime(PHOTO_TIMEOUT_MILLISECONDS)),
    200,
    shaped(recognitionSchema),
  );
}

/** What an LLM reads in a search text: the title and the author. */
export async function recogniseText(text: string): Promise<Answer<Recognition>> {
  return answerTo("recogniseText", async () => client.recogniseText({ text }, inTime(TEXT_TIMEOUT_MILLISECONDS)), 200, shaped(recognitionSchema));
}

/** The picture of the cover of a book of the household. */
export async function getBookCover(bookId: string): Promise<Answer<Blob>> {
  return answerTo(
    "getBookCover",
    async () => {
      const { status, data }: HttpAnswer = await client.getBookCover(bookId, inTime());
      // The client gives every answer as a file. One that is no picture is the JSON of a refusal.
      const isJson = data instanceof Blob && !data.type.startsWith("image/");
      return { status, data: isJson ? (JSON.parse(await data.text()) as unknown) : data };
    },
    200,
    (data): data is Blob => data instanceof Blob,
  );
}

/** The address of the cover of a book of the household. */
export function bookCoverUrl(bookId: string): string {
  return client.getGetBookCoverUrl(bookId);
}

/** The address of the cover of a candidate. The core server asks the catalogue. */
export function catalogueCoverUrl(coverId: string): string {
  return client.getGetCatalogueCoverUrl(coverId);
}

export async function startReadingSession(
  readingSessionId: string,
  start: Omit<ReadingStart, "goals"> & { readonly goals?: readonly Skill[] },
): Promise<Answer<WrittenReadingSession, CodeOf<"startReadingSession">>> {
  const { goals, startedAt, ...rest } = start;
  // The offset at that moment tells the core server the day of the reading session (SES-015).
  const body: ReadingStart = {
    ...rest,
    startedAt: atDevice(startedAt),
    ...(goals === undefined ? {} : { goals: [...goals] }),
  };
  return answerToSession(
    "startReadingSession",
    async () => client.startReadingSession(readingSessionId, body, inTime()),
    200,
    names(readingSessionId),
  );
}

export async function stopReading(
  readingSessionId: string,
  stop: ReadingStop,
): Promise<Answer<WrittenReadingSession, CodeOf<"stopReading">>> {
  return answerToSession(
    "stopReading",
    async () => client.stopReading(readingSessionId, stop, inTime()),
    200,
    names(readingSessionId),
  );
}

/** Record the whole list of reading intervals of a reading session. A repeat changes nothing. */
export async function recordTimer(
  readingSessionId: string,
  intervals: readonly ReadingInterval[],
): Promise<Answer<WrittenReadingSession, CodeOf<"recordTimer">>> {
  return answerToSession(
    "recordTimer",
    async () => client.recordTimer(readingSessionId, { intervals: withOffsets(intervals) }, inTime()),
    200,
    names(readingSessionId),
  );
}

type WithLists<Body> = Omit<Body, "unknownWords" | "intervals"> & {
  readonly unknownWords?: readonly NamedWord[];
  readonly intervals?: readonly ReadingInterval[];
};

/** The body of a hand-in, with lists of its own. A hand-in without one carries none. */
function withLists<Body>({ unknownWords, intervals, ...body }: WithLists<Body>) {
  return {
    ...body,
    ...(intervals === undefined ? {} : { intervals: withOffsets(intervals) }),
    ...(unknownWords === undefined ? {} : { unknownWords: [...unknownWords] }),
  };
}

export async function submitSummary(
  readingSessionId: string,
  summary: WithLists<NewSummary>,
): Promise<Answer<WrittenReadingSession, CodeOf<"submitSummary">>> {
  return answerToSession(
    "submitSummary",
    async () => client.submitSummary(readingSessionId, withLists<NewSummary>(summary), inTime()),
    200,
    names(readingSessionId),
  );
}

/** Hand in a stopped reading session without a summary. */
export async function completeWithoutSummary(
  readingSessionId: string,
  completion: WithLists<Completion>,
): Promise<Answer<WrittenReadingSession, CodeOf<"completeWithoutSummary">>> {
  return answerToSession(
    "completeWithoutSummary",
    async () =>
      client.completeWithoutSummary(readingSessionId, withLists<Completion>(completion), inTime()),
    200,
    names(readingSessionId),
  );
}

/** The underlined and the hard words of the pages of a reading session. */
export async function suggestWords(readingSessionId: string): Promise<Answer<WordSuggestions>> {
  return answerTo(
    "suggestWords",
    async () => client.suggestWords(readingSessionId, inTime(SUGGESTION_TIMEOUT_MILLISECONDS)),
    200,
    shaped(contract.SuggestWordsResponse),
  );
}

/** One page of the unknown words of the signed-in account. */
export async function listUnknownWords(page: number): Promise<Answer<UnknownWordPage>> {
  return answerTo(
    "listUnknownWords",
    async () => client.listUnknownWords({ page }, inTime()),
    200,
    shaped(contract.ListUnknownWordsResponse),
  );
}

/** Tell that every photo of a handed-in reading session has its answer. */
export async function requestAssessment(
  readingSessionId: string,
  request: AssessmentRequest,
): Promise<Answer<undefined, CodeOf<"requestAssessment">>> {
  return answerToSession(
    "requestAssessment",
    async () => client.requestAssessment(readingSessionId, request, inTime()),
    204,
    isNoContent,
  );
}

export async function answerQuestion(
  readingSessionId: string,
  questionId: string,
  answer: AnswerOfQuestion,
): Promise<Answer<WrittenReadingSession, CodeOf<"answerQuestion">>> {
  return answerToSession(
    "answerQuestion",
    async () => client.answerQuestion(readingSessionId, questionId, answer, inTime()),
    200,
    names(readingSessionId),
  );
}

export async function stateReadingTime(
  readingSessionId: string,
  stated: StatedReadingTime,
): Promise<Answer<WrittenReadingSession, CodeOf<"stateReadingTime">>> {
  return answerToSession(
    "stateReadingTime",
    async () => client.stateReadingTime(readingSessionId, stated, inTime()),
    200,
    names(readingSessionId),
  );
}

/** The pages that a model reads on a photo. An instance can keep the photo for a while. */
export async function scanPages(
  readingSessionId: string,
  scanId: string,
  { bytes, mediaType }: Photo,
  takenAt: string,
  retakeOf?: string,
): Promise<Answer<ScannedPages, CodeOf<"scanPages">>> {
  return answerToSession(
    "scanPages",
    async () =>
      client.scanPages(
        readingSessionId,
        scanId,
        { photo: base64Of(bytes), mediaType, takenAt, ...(retakeOf === undefined ? {} : { retakeOf }) },
        inTime(PAGE_TIMEOUT_MILLISECONDS),
      ),
    200,
    shaped(contract.ScanPagesResponse),
  );
}

export async function removeScan(
  readingSessionId: string,
  scanId: string,
): Promise<Answer<undefined, CodeOf<"removeScan">>> {
  return answerToSession(
    "removeScan",
    async () => client.removeScan(readingSessionId, scanId, inTime(REMOVAL_TIMEOUT_MILLISECONDS)),
    204,
    isNoContent,
  );
}

export async function finishBook(
  bookId: string,
  finished: BookFinished,
): Promise<Answer<undefined, CodeOf<"finishBook">>> {
  return answerToSession("finishBook", async () => client.finishBook(bookId, finished, inTime()), 204, isNoContent);
}

/** Delete a reading session that is not handed in. A later start with its identifier is refused. */
export async function discardReadingSession(
  readingSessionId: string,
): Promise<Answer<undefined, CodeOf<"discardReadingSession">>> {
  return answerToSession(
    "discardReadingSession",
    async () => client.discardReadingSession(readingSessionId, inTime()),
    204,
    isNoContent,
  );
}

/** The reading sessions of the signed-in account that are not handed in, in the order in which they started. */
export async function listUnfinishedReadingSessions(): Promise<Answer<readonly ReadingSession[]>> {
  const answer = await answerTo(
    "listUnfinishedReadingSessions",
    async () => client.listUnfinishedReadingSessions(inTime()),
    200,
    shaped(contract.ListUnfinishedReadingSessionsResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.readingSessions } : answer;
}

/** For each book of the signed-in account that has one, the reading session handed in last. */
export async function listBookmarks(): Promise<Answer<readonly Bookmark[]>> {
  const answer = await answerTo(
    "listBookmarks",
    async () => client.listBookmarks(inTime()),
    200,
    shaped(contract.ListBookmarksResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.bookmarks } : answer;
}

/** The points and the streak of the signed-in account. */
export async function getBalance(): Promise<Answer<AccountBalance>> {
  return answerTo("getBalance", async () => client.getBalance(inTime()), 200, shaped(contract.GetBalanceResponse));
}

// The three answers of a challenge hold one schema. It has no required property, so an answer of another kind
// would pass it: "no challenge" is the empty object.
function isChallengeOfDay(data: unknown): data is ChallengeOfDay {
  return (
    shaped(contract.AskChallengeResponse)(data) && (Object.keys(data).length === 0 || data.challenge !== undefined)
  );
}

/** The challenge of the signed-in account on the date of the device. The core server makes an offer where one is due. */
export async function askChallenge(day: string): Promise<Answer<ChallengeOfDay>> {
  return answerTo("askChallenge", async () => client.askChallenge({ day }, inTime()), 200, isChallengeOfDay);
}

export async function answerChallenge(
  challengeId: string,
  { choice, answeredAt }: ChallengeAnswer,
): Promise<Answer<ChallengeOfDay>> {
  // The offset at that moment tells the core server the date of the answer.
  const body: ChallengeAnswer = {
    choice,
    answeredAt: withOffset(answeredAt, -new Date(answeredAt).getTimezoneOffset()),
  };
  return answerTo(
    "answerChallenge",
    async () => client.answerChallenge(challengeId, body, inTime()),
    200,
    isChallengeOfDay,
  );
}

export async function answerChallengeQuestion(
  challengeId: string,
  questionId: string,
  answer: AnswerOfQuestion,
): Promise<Answer<ChallengeOfDay>> {
  return answerTo(
    "answerChallengeQuestion",
    async () => client.answerChallengeQuestion(challengeId, questionId, answer, inTime()),
    200,
    isChallengeOfDay,
  );
}

/** The books that the signed-in account finished, the one finished last first. */
export async function listFinishedBooks(): Promise<Answer<readonly FinishedBook[]>> {
  const answer = await answerTo(
    "listFinishedBooks",
    async () => client.listFinishedBooks(inTime()),
    200,
    shaped(contract.ListFinishedBooksResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.finishedBooks } : answer;
}

/** The statistics of each handed-in reading session of the account. A key that the app has no name for is no fault. */
export async function getStatistics(): Promise<Answer<readonly ReadingSessionStatistics[]>> {
  const answer = await answerTo(
    "getStatistics",
    async () => client.getStatistics(inTime()),
    200,
    shaped(statisticsSchema),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.readingSessions } : answer;
}

/** The days read of the account, the oldest first. */
export async function listDaysRead(): Promise<Answer<readonly DayRead[]>> {
  const answer = await answerTo(
    "listDaysRead",
    async () => client.listDaysRead(inTime()),
    200,
    shaped(contract.ListDaysReadResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.days } : answer;
}

/** What a parent sees first of the reading of a reader. */
export async function getReadingOfReader(readerId: string): Promise<Answer<ReadingOverview>> {
  return answerTo(
    "getReadingOfReader",
    async () => client.getReadingOfReader(readerId, inTime()),
    200,
    shaped(readingOverviewSchema),
  );
}

/** The statistics of each handed-in reading session of a reader, with the titles of their books. */
export async function getStatisticsOfReader(readerId: string): Promise<Answer<ReaderStatistics>> {
  const answer = await answerTo(
    "getStatisticsOfReader",
    async () => client.getStatisticsOfReader(readerId, inTime()),
    200,
    shaped(readerStatisticsSchema),
  );
  if (answer.kind !== "confirmed") {
    return answer;
  }
  const { readingSessions, bookTitles = [] } = answer.data;
  const titles = new Map(bookTitles.map(({ bookId, title }) => [bookId, title]));
  return { kind: "confirmed", data: { sessions: readingSessions, titles } };
}

/** A page of the reading sessions of a reader, of one book where one is given. */
export async function listReadingSessionsOfReader(
  readerId: string,
  page: number,
  bookId?: string,
): Promise<Answer<ReadingSessionsOfReader>> {
  return answerTo(
    "listReadingSessionsOfReader",
    async () =>
      client.listReadingSessionsOfReader(readerId, { page, ...(bookId === undefined ? {} : { book: bookId }) }, inTime()),
    200,
    shaped(readingSessionsOfReaderSchema),
  );
}

/** One handed-in reading session of a reader, with its book, its day and its unknown words. */
export async function getReadingSessionOfReader(
  readerId: string,
  readingSessionId: string,
): Promise<Answer<ReadingSessionInFull>> {
  return answerTo(
    "getReadingSessionOfReader",
    async () => client.getReadingSessionOfReader(readerId, readingSessionId, inTime()),
    200,
    shaped(sessionOfReaderSchema),
  );
}

/** The books of a reader with how the reading goes, the one read last first. */
export async function listBooksOfReader(readerId: string): Promise<Answer<readonly BookOfReader[]>> {
  const answer = await answerTo(
    "listBooksOfReader",
    async () => client.listBooksOfReader(readerId, inTime()),
    200,
    shaped(booksOfReaderSchema),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.books } : answer;
}

/** The statistics of the account in a book. A key that the app has no name for is no fault. */
export async function getBookProgress(bookId: string): Promise<Answer<readonly Statistic[]>> {
  const answer = await answerTo(
    "getBookProgress",
    async () => client.getBookProgress(bookId, inTime()),
    200,
    shaped(contract.GetBookProgressResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.statistics } : answer;
}

/** What the reader read in a handed-in reading session. The text is missing while the core server has none. */
export async function tellAgain(readingSessionId: string, language: LanguageCode): Promise<Answer<Retelling>> {
  return answerTo(
    "tellAgain",
    async () => client.tellAgain(readingSessionId, language, inTime(RETELLING_TIMEOUT_MILLISECONDS)),
    200,
    shaped(contract.TellAgainResponse),
  );
}

export async function getReadingSession(readingSessionId: string): Promise<Answer<ReadingSession>> {
  return answerTo(
    "getReadingSession",
    async () => client.getReadingSession(readingSessionId, inTime()),
    200,
    shaped(contract.GetReadingSessionResponse),
  );
}
