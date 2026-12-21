// One suite of scenarios on both stand-ins of the core server: the fake core
// server of the tests and the mock household of `make run-web`. Each scenario
// goes through the port of the logic, so it also checks how each stand-in
// turns the answer of the core server into an `Answer`.
import { describe, expect, test } from "vitest";

import * as api from "../api";
import type { Api, Answer } from "../logic/ports";
import { fakeCoreServer, fakeStorage, PASSWORD, SCORE } from "../test/fakes";
import { mockApi } from "../test/setup";
import { BOOK_PAGE_COUNT_MAX, BOOK_TITLE_MAX_LENGTH, SUMMARY_MAX_LENGTH } from "./core-server";
import { mockHouseholdHandlers } from "./household";

const bookworm = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader" } as const;
const storyteller = { id: "00000000-0000-4000-8000-00000000000c", name: "storyteller", role: "parent" } as const;

const first = "00000000-0000-4000-8000-000000000001";
const unknownBook = "00000000-0000-4000-8000-0000000000ff";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const later = "2026-03-14T16:30:00.000Z";
const summary = { text: "A fox outwits a crow.", writtenAt };

interface StandIn {
  readonly name: string;
  /** A new household without books, on which no account is signed in. */
  readonly open: () => Api;
}

const standIns: readonly StandIn[] = [
  { name: "the fake core server", open: () => fakeCoreServer([bookworm, storyteller]) },
  {
    name: "the mock household",
    open: () => {
      mockApi.use(...mockHouseholdHandlers(fakeStorage()));
      return api;
    },
  },
];

function rejected(code: string): { readonly kind: "rejected"; readonly code: string } {
  return { kind: "rejected", code };
}

const notSignedIn = { kind: "notSignedIn" } as const;
const confirmed = { kind: "confirmed" } as const;

async function dataOf<Data>(answer: Promise<Answer<Data>>): Promise<Data> {
  const settled = await answer;
  if (settled.kind !== "confirmed") {
    throw new Error(`The stand-in answered ${settled.kind}.`);
  }
  return settled.data;
}

describe.each(standIns)("$name", ({ open }) => {
  /** A household in which bookworm is signed in and has added one book. */
  async function signedInWithBook(): Promise<{ readonly server: Api; readonly bookId: string }> {
    const server = open();
    await dataOf(server.signIn({ name: bookworm.name, password: PASSWORD }));
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: "en" }));
    return { server, bookId: book.id };
  }

  async function reading(): Promise<{ readonly server: Api; readonly bookId: string }> {
    const made = await signedInWithBook();
    await dataOf(made.server.startReadingSession(first, { bookId: made.bookId, startedAt }));
    return made;
  }

  async function awaitingSummary(): Promise<Api> {
    const { server } = await reading();
    await dataOf(server.stopReading(first, { stoppedAt }));
    return server;
  }

  test("the core flow: a reader signs in, adds a book, completes a reading session with a summary and gets its assessment", async () => {
    const server = open();

    expect(await server.signIn({ name: bookworm.name, password: PASSWORD })).toMatchObject({
      kind: "confirmed",
      data: { name: bookworm.name },
    });
    const book = await dataOf(server.addBook({ title: "The Fox and the Crow", language: "en", pageCount: 48 }));
    expect(book).toMatchObject({ title: "The Fox and the Crow", language: "en", pageCount: 48 });
    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [book] });
    expect(await server.startReadingSession(first, { bookId: book.id, startedAt })).toMatchObject(confirmed);
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
    expect(await server.stopReading(first, { stoppedAt })).toMatchObject(confirmed);
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);

    // The assessment worker answers some time after the summary.
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "completed" });
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({
      state: "completed",
      assessment: { score: SCORE },
    });
  });

  test("every operation but the sign-in and the sign-out is answered 'not signed in' without a sign-in", async () => {
    const { server, bookId } = await reading();

    await server.signOut();

    expect(await server.getAccount()).toEqual(notSignedIn);
    expect(await server.listBooks()).toEqual(notSignedIn);
    expect(await server.addBook({ title: "The Fox and the Crow", language: "en" })).toEqual(notSignedIn);
    expect(await server.startReadingSession(first, { bookId, startedAt })).toEqual(notSignedIn);
    expect(await server.stopReading(first, { stoppedAt })).toEqual(notSignedIn);
    expect(await server.submitSummary(first, summary)).toEqual(notSignedIn);
    expect(await server.getReadingSession(first)).toEqual(notSignedIn);
  });

  test("the books are those of the household, and a reading session is that of its account", async () => {
    const { server, bookId } = await reading();

    await dataOf(server.signIn({ name: storyteller.name, password: PASSWORD }));

    expect(await server.listBooks()).toMatchObject({ kind: "confirmed", data: [{ id: bookId }] });
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_unknown"));
    expect(await server.startReadingSession(first, { bookId, startedAt })).toEqual(
      rejected("reading_session_conflict"),
    );
  });

  test("a book with a blank title is rejected", async () => {
    const { server, bookId } = await signedInWithBook();

    expect(await server.addBook({ title: "  ", language: "en" })).toEqual(rejected("book_title_blank"));
    expect(await server.listBooks()).toEqual({ kind: "confirmed", data: [expect.objectContaining({ id: bookId })] });
  });

  test("a reading session of a book that the household does not have is rejected", async () => {
    const { server } = await signedInWithBook();

    expect(await server.startReadingSession(first, { bookId: unknownBook, startedAt })).toEqual(
      rejected("book_unknown"),
    );
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  });

  test("a book is checked in the order of the core server: title, language, page count", async () => {
    const { server } = await signedInWithBook();
    const title = "a".repeat(BOOK_TITLE_MAX_LENGTH);

    expect(await server.addBook({ title: title + "a", language: "en" })).toEqual(rejected("book_title_too_long"));
    expect(await server.addBook({ title: ` ${title} `, language: "en" })).toMatchObject(confirmed);
    expect(await server.addBook({ title: title + "a", language: "dutch", pageCount: 0 })).toEqual(
      rejected("book_title_too_long"),
    );
    expect(await server.addBook({ title: "x", language: "dutch", pageCount: 0 })).toEqual(
      rejected("language_malformed"),
    );
    for (const language of ["", "e", "n1", "en-GB", "\u00f1l"]) {
      expect(await server.addBook({ title: "x", language })).toEqual(rejected("language_malformed"));
    }
    expect(await dataOf(server.addBook({ title: "x", language: " FR " }))).toMatchObject({ language: "fr" });
    expect(await dataOf(server.addBook({ title: "x", language: "fry" }))).toMatchObject({ language: "fry" });
    for (const pageCount of [-1, 0, BOOK_PAGE_COUNT_MAX + 1]) {
      expect(await server.addBook({ title: "x", language: "en", pageCount })).toEqual(
        rejected("book_page_count_out_of_range"),
      );
    }
    expect(await server.addBook({ title: "x", language: "en", pageCount: 1 })).toMatchObject(confirmed);
    expect(await server.addBook({ title: "x", language: "en", pageCount: BOOK_PAGE_COUNT_MAX })).toMatchObject(
      confirmed,
    );
  });

  test("a rejected book is not added", async () => {
    const { server } = await signedInWithBook();

    await server.addBook({ title: "x", language: "e" });

    expect(await dataOf(server.listBooks())).toHaveLength(1);
  });

  test("a start of a taken identifier with an unknown book names the book", async () => {
    const { server } = await reading();

    expect(await server.startReadingSession(first, { bookId: unknownBook, startedAt })).toEqual(
      rejected("book_unknown"),
    );
  });

  test("a write of a reading session that was never started is rejected as unknown", async () => {
    const { server } = await signedInWithBook();

    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_unknown"));
    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_unknown"));
    expect(await server.getReadingSession(first)).toEqual(rejected("reading_session_unknown"));
  });

  test("a start again with the same content is answered with the recorded state, and another start is a conflict", async () => {
    const { server, bookId } = await reading();
    await dataOf(server.stopReading(first, { stoppedAt }));

    expect(await server.startReadingSession(first, { bookId, startedAt: "2026-03-14T16:00:00Z" })).toMatchObject(
      confirmed,
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
    expect(await server.startReadingSession(first, { bookId, startedAt: later })).toEqual(
      rejected("reading_session_conflict"),
    );
  });

  test("a stop before the start is rejected", async () => {
    const { server } = await reading();

    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T15:59:59.000Z" })).toEqual(
      rejected("reading_session_stopped_before_start"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
  });

  test("a stop again at the same moment is answered with the recorded state, and a stop at another moment is rejected", async () => {
    const server = await awaitingSummary();

    expect(await server.stopReading(first, { stoppedAt: "2026-03-14T16:20:00Z" })).toMatchObject(confirmed);
    expect(await server.stopReading(first, { stoppedAt: later })).toEqual(rejected("reading_session_not_reading"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary", stoppedAt });
  });

  test("a stop repeated after the summary is rejected, at the same moment too", async () => {
    const server = await awaitingSummary();
    await dataOf(server.submitSummary(first, summary));

    expect(await server.stopReading(first, { stoppedAt })).toEqual(rejected("reading_session_not_reading"));
    expect(await server.stopReading(first, { stoppedAt: later })).toEqual(rejected("reading_session_not_reading"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "completed" });
  });

  test("a summary of a reading session that is not stopped is rejected", async () => {
    const { server } = await reading();

    expect(await server.submitSummary(first, summary)).toEqual(rejected("reading_session_not_awaiting_summary"));
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "reading" });
  });

  test("a blank summary and a summary written before the stop are rejected", async () => {
    const server = await awaitingSummary();

    expect(await server.submitSummary(first, { text: " \n ", writtenAt })).toEqual(rejected("summary_blank"));
    expect(await server.submitSummary(first, { ...summary, writtenAt: "2026-03-14T16:19:59.000Z" })).toEqual(
      rejected("summary_written_before_stop"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "awaiting_summary" });
  });

  test("a summary of the maximum length is accepted, a longer one is rejected before the moment is checked", async () => {
    const server = await awaitingSummary();
    const longer = { text: ` ${"a".repeat(SUMMARY_MAX_LENGTH + 1)} `, writtenAt: "2026-03-14T16:19:59.000Z" };

    expect(await server.submitSummary(first, longer)).toEqual(rejected("summary_too_long"));
    expect(await server.submitSummary(first, { text: " ", writtenAt: later })).toEqual(rejected("summary_blank"));
    expect(await server.submitSummary(first, { text: `\n${"a".repeat(SUMMARY_MAX_LENGTH)} `, writtenAt })).toMatchObject(
      confirmed,
    );
  });

  test("a summary again with the same content is answered with the recorded state, and another summary is rejected", async () => {
    const server = await awaitingSummary();
    await dataOf(server.submitSummary(first, summary));

    expect(await server.submitSummary(first, summary)).toMatchObject(confirmed);
    expect(await server.submitSummary(first, { text: "A crow outwits a fox.", writtenAt })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
    expect(await server.submitSummary(first, { ...summary, writtenAt: later })).toEqual(
      rejected("reading_session_not_awaiting_summary"),
    );
    expect(await dataOf(server.getReadingSession(first))).toMatchObject({ state: "completed" });
  });
});
