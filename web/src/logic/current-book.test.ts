import { signal, type Signal } from "@preact/signals";
import { afterEach, expect, test } from "vitest";

import { fakeBookId, fakeStorage, type FakeStorage } from "../test/fakes";
import { createCurrentBook, currentBookKey, type CurrentBook } from "./current-book";
import { faults, takeFaults } from "./faults";
import type { Book } from "./ports";
import { knownLanguage } from "../mock/language";

const bookworm = "00000000-0000-4000-8000-00000000000a";
const storyteller = "00000000-0000-4000-8000-00000000000c";

function book(number: number, title: string): Book {
  return { id: fakeBookId(number), title, language: knownLanguage("en"), hasCover: false };
}

const fox = book(1, "The Fox and the Crow");
const owl = book(2, "The Owl and the Pussycat");
const hare = book(3, "The Hare and the Tortoise");

interface Device {
  readonly storage: FakeStorage;
  readonly accountId: Signal<string | null>;
  readonly list: Signal<readonly Book[]>;
  readonly currentBook: CurrentBook;
}

function device(books: readonly Book[], storage: FakeStorage = fakeStorage()): Device {
  const accountId = signal<string | null>(bookworm);
  const list = signal<readonly Book[]>(books);
  return { storage, accountId, list, currentBook: createCurrentBook({ storage, accountId, list }) };
}

afterEach(() => {
  takeFaults();
});

test("without a choice the current book is the book added last", () => {
  const { currentBook } = device([fox, owl, hare]);

  expect(currentBook.current.value).toEqual(hare);
  expect(currentBook.others.value).toEqual([fox, owl]);
});

test("without books there is no current book and no other book", () => {
  const { currentBook } = device([]);

  expect(currentBook.current.value).toBeNull();
  expect(currentBook.others.value).toEqual([]);
});

test("a chosen book is the current book, and the others follow in the order of adding", () => {
  const { currentBook } = device([fox, owl, hare]);

  currentBook.choose(owl.id);

  expect(currentBook.current.value).toEqual(owl);
  expect(currentBook.others.value).toEqual([fox, hare]);
});

test("a choice survives a reload", () => {
  const first = device([fox, owl, hare]);
  first.currentBook.choose(fox.id);

  const reloaded = device([fox, owl, hare], first.storage);

  expect(reloaded.currentBook.current.value).toEqual(fox);
});

test("a stored book that the list lacks gives the book added last", () => {
  const first = device([fox, owl, hare]);
  first.currentBook.choose(fox.id);

  const reloaded = device([owl, hare], first.storage);

  expect(reloaded.currentBook.current.value).toEqual(hare);
});

test("a list that grows shows a stored choice that it lacked before", () => {
  const first = device([fox, owl]);
  first.currentBook.choose(fox.id);
  const reloaded = device([], first.storage);

  reloaded.list.value = [fox, owl];

  expect(reloaded.currentBook.current.value).toEqual(fox);
});

test("each account keeps its own choice", () => {
  const { currentBook, accountId } = device([fox, owl, hare]);
  currentBook.choose(fox.id);

  accountId.value = storyteller;
  expect(currentBook.current.value).toEqual(hare);
  currentBook.choose(owl.id);

  accountId.value = bookworm;
  expect(currentBook.current.value).toEqual(fox);
  accountId.value = storyteller;
  expect(currentBook.current.value).toEqual(owl);
});

test("nothing is stored or shown without an account", () => {
  const { currentBook, accountId, storage } = device([fox, owl]);
  accountId.value = null;

  currentBook.choose(fox.id);

  expect(storage.getItem(currentBookKey(bookworm))).toBeNull();
  expect(currentBook.current.value).toEqual(owl);
});

test("a value that cannot be read is a fault, and the book added last is current", () => {
  const storage = fakeStorage();
  storage.setItem(currentBookKey(bookworm), JSON.stringify({ unexpected: true }));

  const { currentBook } = device([fox, owl], storage);

  expect(currentBook.current.value).toEqual(owl);
  expect(faults.value).toContainEqual(
    expect.objectContaining({ kind: "unreadableStoredValue", value: "currentBook" }),
  );
});

test("a storage that refuses the write keeps the choice in memory", () => {
  const { currentBook, storage } = device([fox, owl]);
  storage.refuseWrites();

  currentBook.choose(fox.id);

  expect(currentBook.current.value).toEqual(fox);
  expect(faults.value).toContainEqual(expect.objectContaining({ kind: "storageRefused", action: "write" }));
});

test("a choice of a book that the list lacks is ignored", () => {
  const { currentBook } = device([fox, owl]);

  currentBook.choose(hare.id);

  expect(currentBook.current.value).toEqual(owl);
});
