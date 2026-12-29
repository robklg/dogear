import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeStorage } from "../test/fakes";
import { chosenReaderBookKey, createChosenReaderBook } from "./chosen-reader-book";

const one = "00000000-0000-4000-8000-00000000000c";
const other = "00000000-0000-4000-8000-00000000000d";
const child = "00000000-0000-4000-8000-00000000000a";
const book = "00000000-0000-4000-8000-000000000001";

test("SCREEN-104 the chosen book is kept with its reader, for each account, as identifiers only", () => {
  const storage = fakeStorage();
  const accountId = signal<string | null>(one);
  const chosen = createChosenReaderBook({ storage, accountId });
  expect(chosen.held.value).toEqual({ accountId: one, readerId: null, bookId: null });

  chosen.choose(child, book);

  expect(chosen.held.value).toEqual({ accountId: one, readerId: child, bookId: book });
  expect(storage.getItem(chosenReaderBookKey(one))).toBe(JSON.stringify({ readerId: child, bookId: book }));

  accountId.value = other;
  expect(chosen.held.value).toEqual({ accountId: other, readerId: null, bookId: null });
  accountId.value = one;
  expect(chosen.held.value?.bookId).toBe(book);
});

test("SCREEN-104 without an account no chosen book is read or written", () => {
  const chosen = createChosenReaderBook({ storage: fakeStorage(), accountId: signal<string | null>(null) });

  chosen.choose(child, book);

  expect(chosen.held.value).toBeNull();
});
