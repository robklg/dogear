import { expect, test } from "vitest";

import { fakeBookId, fakeStorage } from "../test/fakes";
import { knownLanguage } from "../mock/language";
import { takeFaults } from "./faults";
import type { Book } from "./ports";
import { booksKey, forgetBooks, keepBooks, storedBooks } from "./stored-books";

const bookworm = "00000000-0000-4000-8000-00000000000a";
const storyteller = "00000000-0000-4000-8000-00000000000c";
const fox: Book = {
  id: fakeBookId(1),
  title: "The Fox and the Crow",
  language: knownLanguage("en"),
  author: "Aesop",
  pageCount: 48,
  hasCover: true,
};
const owl: Book = { id: fakeBookId(2), title: "The Owl and the Pussycat", language: knownLanguage("fr"), hasCover: false };

test("DEVICE-010 the device gives back the books as they were kept, in their order", () => {
  const storage = fakeStorage();

  keepBooks(storage, bookworm, [owl, fox]);

  expect(storedBooks(storage, bookworm)).toEqual([owl, fox]);
});

test("DEVICE-010 the books of one account are not those of another, and forgetting them leaves none", () => {
  const storage = fakeStorage();
  keepBooks(storage, bookworm, [fox]);

  expect(storedBooks(storage, storyteller)).toBeNull();
  forgetBooks(storage, bookworm);

  expect(storedBooks(storage, bookworm)).toBeNull();
});

test("BOOK-016 a book of another account that an earlier version stored is left out", () => {
  const storage = fakeStorage();
  const ofAnother = { ...owl, belongsTo: ["Bookworm"] };
  const ofNobody = { ...fox, id: fakeBookId(3), belongsTo: [] };
  storage.setItem(booksKey(storyteller), JSON.stringify([fox, ofAnother, ofNobody]));

  expect(storedBooks(storage, storyteller)).toEqual([fox]);
  expect(takeFaults()).toEqual([]);
});

test.each([
  ["no JSON", "{"],
  ["no list", JSON.stringify({ fox })],
  ["a book without a title", JSON.stringify([{ ...fox, title: undefined }])],
  ["a book in no known language", JSON.stringify([{ ...fox, language: "tlh" }])],
  ["a page count that is no number", JSON.stringify([{ ...fox, pageCount: "48" }])],
  ["an author that is no text", JSON.stringify([{ ...fox, author: 1 }])],
  ["a book that does not say whether it has a cover", JSON.stringify([{ ...fox, hasCover: undefined }])],
])("DEVICE-010 FAULT-001 a stored list with %s is a fault, is set aside and counts as none", (_name, text) => {
  const storage = fakeStorage();
  storage.setItem(booksKey(bookworm), text);

  expect(storedBooks(storage, bookworm)).toBeNull();

  expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "books" }]);
  expect(storage.getItem(`${booksKey(bookworm)}.unreadable`)).toBe(text);
});
