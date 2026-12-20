// The only module that calls the generated client. It turns HTTP answers into
// values that the logic understands.
import * as v from "valibot";

import { isRejectionCode, type Answer } from "../logic/ports";
import { isRecord } from "../logic/shape";
import * as client from "./generated/client";
import type {
  Account,
  Book,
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

// A request without an answer after this time counts as unanswered, so the
// request behind it does not wait for as long as the browser keeps trying.
function inTime(): RequestInit {
  return { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MILLISECONDS) };
}

/** What the answer to a write must hold. The logic uses nothing else of it. */
export type WrittenReadingSession = Pick<ReadingSession, "id">;

// A write is confirmed by the identifier alone, so an open tab keeps working
// when a later contract gives a reading session a shape that this code does not know.
function names(readingSessionId: string): (data: unknown) => data is WrittenReadingSession {
  return (data): data is WrittenReadingSession => isRecord(data) && data["id"] === readingSessionId;
}

function refusalOf(answer: HttpAnswer): Answer<never> {
  const code = isRecord(answer.data) ? answer.data["code"] : undefined;
  if (answer.status < 400 || answer.status >= 500) {
    return unreachable;
  }
  if (code === "not_signed_in") {
    return { kind: "notSignedIn" };
  }
  return isRejectionCode(code) ? { kind: "rejected", code } : unreachable;
}

async function answerTo<Data>(
  request: Promise<HttpAnswer>,
  confirmedStatus: number,
  isData: (data: unknown) => data is Data,
): Promise<Answer<Data>> {
  let answer: HttpAnswer;
  try {
    answer = await request;
  } catch {
    // No answer in time, or a body that is not JSON.
    return unreachable;
  }
  if (answer.status !== confirmedStatus) {
    return refusalOf(answer);
  }
  return isData(answer.data) ? { kind: "confirmed", data: answer.data } : unreachable;
}

export async function isServerHealthy(): Promise<boolean> {
  try {
    // The generated type promises the status 200. The network does not.
    const status: number = (await client.getHealth(inTime())).status;
    return status === 200;
  } catch {
    // No answer, or an answer that is not the contract's: the server is unreachable.
    return false;
  }
}

export function signIn(credentials: Credentials): Promise<Answer<Account>> {
  return answerTo(client.signIn(credentials, inTime()), 200, shaped(contract.SignInResponse));
}

export function signOut(): Promise<Answer<undefined>> {
  return answerTo(client.signOut(inTime()), 204, isNoContent);
}

export function getAccount(): Promise<Answer<Account>> {
  return answerTo(client.getAccount(inTime()), 200, shaped(contract.GetAccountResponse));
}

/** The books of the household, in the order in which they were added. */
export async function listBooks(): Promise<Answer<readonly Book[]>> {
  const answer = await answerTo(client.listBooks(inTime()), 200, shaped(contract.ListBooksResponse));
  return answer.kind === "confirmed" ? { kind: "confirmed", data: answer.data.books } : answer;
}

export function addBook(book: NewBook): Promise<Answer<Book>> {
  return answerTo(client.addBook(book, inTime()), 201, shaped(contract.AddBookResponse));
}

export function startReadingSession(
  readingSessionId: string,
  start: ReadingStart,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(
    client.startReadingSession(readingSessionId, start, inTime()),
    200,
    names(readingSessionId),
  );
}

export function stopReading(
  readingSessionId: string,
  stop: ReadingStop,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(client.stopReading(readingSessionId, stop, inTime()), 200, names(readingSessionId));
}

export function submitSummary(
  readingSessionId: string,
  summary: NewSummary,
): Promise<Answer<WrittenReadingSession>> {
  return answerTo(client.submitSummary(readingSessionId, summary, inTime()), 200, names(readingSessionId));
}

export function getReadingSession(readingSessionId: string): Promise<Answer<ReadingSession>> {
  return answerTo(client.getReadingSession(readingSessionId, inTime()),
    200,
    shaped(contract.GetReadingSessionResponse),
  );
}
