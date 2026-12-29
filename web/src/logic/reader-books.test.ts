import { signal } from "@preact/signals";
import { afterEach, expect, test } from "vitest";

import { locale } from "../messages";
import { knownLanguage } from "../mock/language";
import { fakeBookId, fakeClock, fakeScheduler, settled } from "../test/fakes";
import type { Answer, BookOfReader } from "./ports";
import { createReaderBooks, type ShownFigure } from "./reader-books";

const reader = "00000000-0000-4000-8000-00000000000a";

afterEach(() => {
  locale.value = "en";
});

function bookOf(nth: number, told: Partial<BookOfReader> = {}): BookOfReader {
  return {
    book: {
      id: fakeBookId(nth),
      title: "The Fox and the Crow",
      author: "Aesop",
      language: knownLanguage("en"),
      pageCount: 48,
      hasCover: false,
    },
    statistics: [],
    figures: [],
    usualFigures: [],
    ...told,
  };
}

const read = [
  { key: "reading_sessions", value: 3 },
  { key: "reading_minutes", value: 60 },
  { key: "pages", value: 4 },
  { key: "points", value: 12 },
];

function made(books: readonly BookOfReader[], down = false) {
  let asked = 0;
  const chosen = signal<string | null>(null);
  const clock = fakeClock();
  const opened: string[] = [];
  const known: (readonly string[])[] = [];
  const shown = signal(true);
  const logic = createReaderBooks({
    api: {
      listBooksOfReader: async (): Promise<Answer<readonly BookOfReader[]>> => {
        asked += 1;
        return Promise.resolve(down ? { kind: "unreachable" } : { kind: "confirmed", data: books });
      },
    },
    scheduler: fakeScheduler(),
    accountId: signal<string | null>("00000000-0000-4000-8000-00000000000c"),
    readerId: signal<string | null>(reader),
    shown,
    maySend: signal(true),
    unanswered: signal(false),
    clock,
    onNotSignedIn: () => undefined,
    covers: { ofBook: (id) => `/covers/${id}` },
    name: signal("Bookworm"),
    chosenBookId: chosen,
    onChosen: (readerId, bookId) => {
      chosen.value = bookId;
      opened.push(`${readerId} ${bookId}`);
    },
    onKnown: ({ bookIds }) => {
      known.push(bookIds);
    },
  });
  return {
    logic,
    shown,
    opened,
    known,
    asked: () => asked,
  };
}

const rows = (figures: readonly ShownFigure[] | undefined) =>
  figures?.map(({ key, book, usual }) => [key, book, usual]);

test("SCREEN-104 each book has its place, statistics and each figure beside the usual one", async () => {
  const { logic, known } = made([
    bookOf(1, {
      lastPage: 21,
      statistics: read,
      figures: [
        { key: "understanding", value: 80 },
        { key: "unknown_words_rate", value: 25 },
      ],
      usualFigures: [
        { key: "understanding", value: 70 },
        { key: "reading_speed", value: 110 },
      ],
    }),
    bookOf(2, { finishedAt: "2026-03-01T10:00:00Z" }),
  ]);
  expect(logic.shown.value).toBeNull();
  expect(logic.notice.value).toBe("readerReadingAwaited");
  await settled();

  const [first, second] = logic.shown.value ?? [];
  expect(first).toMatchObject({
    title: "The Fox and the Crow",
    author: "Aesop",
    cover: null,
    place: { message: "readerBookPageOf", values: { page: "21", count: "48" } },
    read: true,
    missing: true,
  });
  expect(first?.statistics.map(({ key }) => key)).toEqual(["reading_sessions", "reading_minutes", "pages", "points"]);
  expect(rows(first?.figures)).toEqual([
    ["understanding", "80%", "70%"],
    ["reading_speed", null, "110"],
    ["unknown_words_rate", "2.5", null],
  ]);
  expect(second).toMatchObject({ place: { message: "readerBookFinished" }, read: false, figures: [] });
  expect(logic.hint.value).toEqual({ message: "readerFiguresHint", values: { reader: "Bookworm" } });
  expect(logic.none.value).toBeNull();
  expect(known).toEqual([[fakeBookId(1), fakeBookId(2)]]);

  locale.value = "nl";
  expect(logic.shown.value?.[0]?.figures[2]?.book).toBe("2,5");
});

test("SCREEN-104 a row that neither has does not show, and without any figure there is no hint", async () => {
  const { logic } = made([bookOf(1, { statistics: read })]);
  await settled();

  expect(logic.shown.value?.[0]).toMatchObject({ figures: [], missing: false });
  expect(logic.hint.value).toBeNull();
});

test("SCREEN-104 a book is chosen, and the move to it asks nothing", async () => {
  const { logic, opened, asked, shown } = made([
    bookOf(1),
    bookOf(2, { statistics: read, usualFigures: [{ key: "reading_speed", value: 90 }] }),
  ]);
  await settled();
  expect(logic.book.value).toBeNull();
  expect(logic.bookHint.value).toBeNull();

  logic.choose(fakeBookId(2));
  shown.value = true;
  await settled();

  expect(opened).toEqual([`${reader} ${fakeBookId(2)}`]);
  expect(logic.book.value?.id).toBe(fakeBookId(2));
  expect(logic.bookHint.value).not.toBeNull();
  expect(asked()).toBe(1);
});

test("SCREEN-104 a reader without books has one line", async () => {
  const { logic } = made([]);
  await settled();

  expect(logic.shown.value).toEqual([]);
  expect(logic.none.value).toEqual({ message: "readerBooksNone", values: { reader: "Bookworm" } });
  expect(logic.notice.value).toBeNull();
});

test("SCREEN-104 without an answer the books are awaited, and in an outage out of reach", async () => {
  const { logic } = made([bookOf(1)], true);
  expect(logic.notice.value).toBe("readerReadingAwaited");
  await settled();

  expect(logic.shown.value).toBeNull();
  expect(logic.notice.value).toBe("readerReadingOffline");
});
