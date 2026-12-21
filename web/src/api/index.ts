// The only module that calls the generated client. It turns HTTP answers into
// values that the logic understands.
import * as v from "valibot";

import { errorName, faultOf, reportFault } from "../logic/faults";
import { isRejectionCode, type Answer, type Operation } from "../logic/ports";
import { isRecord } from "../logic/shape";
import * as client from "./generated/client";
import type {
  Account,
  Book,
  Candidate,
  Credentials,
  NewBook,
  NewSummary,
  ReadingSession,
  ReadingStart,
  ReadingStop,
} from "./generated/client.schemas";
import * as contract from "./generated/validators";

export type { Answer, ProblemCode, RejectionCode } from "../logic/ports";
export type {
  Account,
  Assessment,
  Book,
  Candidate,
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

// Whether data from the network has the shape that the HTTP contract promises
// for an operation. The validator is generated from the contract, and the
// compiler compares what it lets through with the type that a function returns.
function shaped<Schema extends v.GenericSchema>(
  validator: Schema,
): (data: unknown) => data is v.InferOutput<Schema> {
  return (data): data is v.InferOutput<Schema> => v.is(validator, data);
}

function isNoContent(data: unknown): data is undefined {
  return data === undefined;
}

const REQUEST_TIMEOUT_MILLISECONDS = 10_000;
// The core server may take 10 seconds to ask the catalogue, and adds the book
// with its cover only then.
const CATALOGUE_TIMEOUT_MILLISECONDS = 15_000;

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

// An answer that the HTTP contract does not describe is a fault. The request
// counts as unanswered, so a write stays on the device and is repeated.
function outsideContract(operation: Operation, status: number): Answer<never> {
  reportFault({ kind: "outsideContract", operation, status });
  return unreachable;
}

function refusalOf(operation: Operation, answer: HttpAnswer): Answer<never> {
  const { status } = answer;
  const code = isRecord(answer.data) ? answer.data["code"] : undefined;
  // The one failure that the core server names: the catalogue does not answer.
  const isOutageOfCatalogue = status === 503 && code === "book_catalogue_unavailable";
  if (status >= 500 && !isOutageOfCatalogue) {
    return unreachable;
  }
  if (status >= 400 && code === "not_signed_in") {
    return { kind: "notSignedIn" };
  }
  return status >= 400 && isRejectionCode(code)
    ? { kind: "rejected", code }
    : outsideContract(operation, status);
}

async function answerTo<Data>(
  operation: Operation,
  send: () => Promise<HttpAnswer>,
  confirmedStatus: number,
  isData: (data: unknown) => data is Data,
): Promise<Answer<Data>> {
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
    return refusalOf(operation, answer);
  }
  return isData(answer.data)
    ? { kind: "confirmed", data: answer.data }
    : outsideContract(operation, answer.status);
}

export async function signIn(credentials: Credentials): Promise<Answer<Account>> {
  return answerTo("signIn", async () => client.signIn(credentials, inTime()), 200, shaped(contract.SignInResponse));
}

export async function signOut(): Promise<Answer<undefined>> {
  return answerTo("signOut", async () => client.signOut(inTime()), 204, isNoContent);
}

export async function getAccount(): Promise<Answer<Account>> {
  return answerTo("getAccount", async () => client.getAccount(inTime()), 200, shaped(contract.GetAccountResponse));
}

/** The books of the household, in the order in which they were added. */
export async function listBooks(): Promise<Answer<readonly Book[]>> {
  const answer = await answerTo(
    "listBooks",
    async () => client.listBooks(inTime()),
    200,
    shaped(contract.ListBooksResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.books } : answer;
}

export async function addBook(book: NewBook): Promise<Answer<Book>> {
  return answerTo(
    "addBook",
    async () => client.addBook(book, inTime(CATALOGUE_TIMEOUT_MILLISECONDS)),
    201,
    shaped(contract.AddBookResponse),
  );
}

/** The candidates of the catalogue for a title or an ISBN, the best match first. */
export async function searchBooks(text: string): Promise<Answer<readonly Candidate[]>> {
  const answer = await answerTo(
    "searchBooks",
    async () => client.searchBooks({ text }, inTime(CATALOGUE_TIMEOUT_MILLISECONDS)),
    200,
    shaped(contract.SearchBooksResponse),
  );
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.candidates } : answer;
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
  start: ReadingStart,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(
    "startReadingSession",
    async () => client.startReadingSession(readingSessionId, start, inTime()),
    200,
    names(readingSessionId),
  );
}

export async function stopReading(
  readingSessionId: string,
  stop: ReadingStop,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(
    "stopReading",
    async () => client.stopReading(readingSessionId, stop, inTime()),
    200,
    names(readingSessionId),
  );
}

export async function submitSummary(
  readingSessionId: string,
  summary: NewSummary,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(
    "submitSummary",
    async () => client.submitSummary(readingSessionId, summary, inTime()),
    200,
    names(readingSessionId),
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
