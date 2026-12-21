import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import {
  fakeBookId,
  fakeCoreServer,
  fakeScheduler,
  settled,
  type FakeCoreServer,
  type FakeScheduler,
} from "../test/fakes";
import { createBooks, type BookForm, type Books } from "./books";
import type { Account, Answer, Book, BookApi } from "./ports";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader" };
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "parent",
};
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: "en", pageCount: 48 };

interface Device {
  readonly server: FakeCoreServer;
  readonly scheduler: FakeScheduler;
  readonly accountId: Signal<string | null>;
  readonly books: Books;
  /** How often the core server answered a request with "not signed in". */
  readonly expired: () => number;
}

function device(householdBooks: readonly Book[] = [fox], api?: (server: FakeCoreServer) => BookApi): Device {
  const server = fakeCoreServer([bookworm, storyteller], householdBooks);
  const scheduler = fakeScheduler();
  const accountId = signal<string | null>(null);
  let expired = 0;
  const books = createBooks({
    api: api?.(server) ?? server,
    scheduler,
    accountId,
    formLanguage: "en",
    onNotSignedIn: () => {
      expired += 1;
    },
  });
  return { server, scheduler, accountId, books, expired: () => expired };
}

/** A core server whose answers arrive when the test says so, in the order of the requests. */
function slowApi(): BookApi & {
  readonly lists: ((answer: Answer<readonly Book[]>) => void)[];
  readonly additions: ((answer: Answer<Book>) => void)[];
} {
  const lists: ((answer: Answer<readonly Book[]>) => void)[] = [];
  const additions: ((answer: Answer<Book>) => void)[] = [];
  return {
    lists,
    additions,
    listBooks: async () =>
      new Promise((resolve) => {
        lists.push(resolve);
      }),
    addBook: async () =>
      new Promise((resolve) => {
        additions.push(resolve);
      }),
  };
}

/** A device on which the core server confirmed the sign-in of bookworm and gave the books. */
async function deviceOfBookworm(
  householdBooks?: readonly Book[],
  api?: (server: FakeCoreServer) => BookApi,
): Promise<Device> {
  const made = device(householdBooks, api);
  made.server.holdSignIn(bookworm);
  made.accountId.value = bookworm.id;
  await settled();
  return made;
}

function fill(form: BookForm, title: string, language: string, pageCount: string): void {
  form.changeTitle(title);
  form.changeLanguage(language);
  form.changePageCount(pageCount);
}

function values(form: BookForm): string[] {
  return [form.title.value, form.language.value, form.pageCount.value];
}

test("the books of the household are asked for when an account is signed in", async () => {
  const { server, accountId, books } = device();
  expect(books.list.value).toEqual([]);

  server.holdSignIn(bookworm);
  accountId.value = bookworm.id;
  expect(books.notice.value).toBe("booksLoading");
  await settled();

  expect(books.list.value).toEqual([fox]);
  expect(books.notice.value).toBeNull();
});

test("a household without books is told to add one", async () => {
  const { books } = await deviceOfBookworm([]);

  expect(books.notice.value).toBe("booksNone");
});

test("the books are asked for again until the core server answers", async () => {
  const { server, scheduler, accountId, books } = device();
  server.holdSignIn(bookworm);
  server.goDown();

  accountId.value = bookworm.id;
  await settled();
  expect(books.notice.value).toBe("booksUnreachable");
  expect(scheduler.delays()).toEqual([1_000]);

  scheduler.runNext();
  await settled();
  expect(scheduler.delays()).toEqual([2_000]);

  server.comeUp();
  scheduler.runNext();
  await settled();
  expect(books.list.value).toEqual([fox]);
  expect(books.notice.value).toBeNull();
  expect(scheduler.delays()).toEqual([]);
});

test("books that wait for a retry are asked for at once when the app wakes", async () => {
  const { server, scheduler, accountId, books } = device();
  server.holdSignIn(bookworm);
  server.goDown();
  accountId.value = bookworm.id;
  await settled();
  server.comeUp();

  await books.wake();

  expect(books.list.value).toEqual([fox]);
  expect(scheduler.delays()).toEqual([]);
});

test("books that the core server gave are not asked for again when the app wakes", async () => {
  const { server, books } = await deviceOfBookworm();
  server.goDown();

  await books.wake();

  expect(books.list.value).toEqual([fox]);
  expect(books.notice.value).toBeNull();
});

test("a request for the books that is answered 'not signed in' ends the sign-in", async () => {
  const { accountId, books, expired } = device();

  accountId.value = bookworm.id;
  await settled();

  expect(expired()).toBe(1);
  expect(books.list.value).toEqual([]);
});

test("the books and the form are forgotten when another account signs in", async () => {
  const { server, accountId, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "fr", "32");

  accountId.value = null;
  server.holdSignIn(storyteller);
  server.pause();
  accountId.value = storyteller.id;

  expect(books.list.value).toEqual([]);
  expect(books.notice.value).toBe("booksLoading");
  expect(values(books.form)).toEqual(["", "en", ""]);
  server.resume();
});

test("an account whose sign-in is confirmed once more finds its books and its form, and the list is asked for again", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en" };
  const { server, accountId, books } = await deviceOfBookworm();
  fill(books.form, "The Hare", "fr", "32");

  // Another tab stored the account again, or the page returned from the back/forward cache.
  accountId.value = null;
  await server.addBook(hare);
  accountId.value = bookworm.id;

  expect(books.list.value).toEqual([fox]);
  expect(books.notice.value).toBeNull();
  expect(values(books.form)).toEqual(["The Hare", "fr", "32"]);
  await settled();
  expect(books.list.value).toEqual([fox, hare]);
});

test("the books that arrive after another account signed in are those of its request", async () => {
  const { server, accountId, books } = device();
  server.holdSignIn(bookworm);
  server.pause();
  accountId.value = bookworm.id;
  accountId.value = null;
  server.resume();
  await settled();

  expect(books.list.value).toEqual([]);
});

test("the title of a book is known by its identifier once the books are there", async () => {
  const { books } = await deviceOfBookworm();

  expect(books.titleOf(fox.id)).toBe("The Fox and the Crow");
  expect(books.titleOf(fakeBookId(9))).toBeNull();
});

test("the form starts in the language that it is given", () => {
  const books = createBooks({
    api: fakeCoreServer([bookworm]),
    scheduler: fakeScheduler(),
    accountId: signal(null),
    formLanguage: "nl",
    onNotSignedIn: () => undefined,
  });

  expect(values(books.form)).toEqual(["", "nl", ""]);
});

test("an added book joins the list, and the form is emptied and says so", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "fr", "32");

  await books.form.submit();

  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "fr", pageCount: 32 };
  expect(server.books).toEqual([fox, hare]);
  expect(books.list.value).toEqual([fox, hare]);
  expect(values(books.form)).toEqual(["", "en", ""]);
  expect(books.form.success.value).toBe("bookAdded");
  expect(books.form.failure.value).toBeNull();
});

test("a page count that is left empty is not sent", async () => {
  const { server, books } = await deviceOfBookworm([]);
  fill(books.form, "The Tortoise and the Hare", "en", " ");

  await books.form.submit();

  expect(server.books).toEqual([{ id: fakeBookId(1), title: "The Tortoise and the Hare", language: "en" }]);
  expect(books.notice.value).toBeNull();
});

test("a book that the core server did not answer is not sent again, and the form keeps its values", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "fr", "32");
  server.goDown();

  await books.form.submit();

  expect(values(books.form)).toEqual(["The Tortoise and the Hare", "fr", "32"]);
  expect(books.form.failure.value).toBe("tryAgainLater");
  expect(books.form.success.value).toBeNull();
  server.comeUp();
  await books.wake();
  expect(server.books).toEqual([fox]);
  expect(books.list.value).toEqual([fox]);
});

test("after a book that the core server did not answer, the list is asked for again until it answers", async () => {
  // The core server adds the book, and its answer is lost.
  const { server, scheduler, books } = await deviceOfBookworm([fox], (core) => ({
    listBooks: async () => core.listBooks(),
    addBook: async (book) => {
      await core.addBook(book);
      core.goDown();
      return { kind: "unreachable" };
    },
  }));
  fill(books.form, "The Tortoise and the Hare", "en", "");

  await books.form.submit();
  await settled();
  expect(books.form.failure.value).toBe("tryAgainLater");
  expect(books.list.value).toEqual([fox]);
  expect(scheduler.delays()).toEqual([1_000]);

  server.comeUp();
  scheduler.runNext();
  await settled();

  expect(books.list.value.map((book) => book.title)).toEqual([
    "The Fox and the Crow",
    "The Tortoise and the Hare",
  ]);
  expect(scheduler.delays()).toEqual([]);
});

test("a list that was asked for before a book was added does not take the book out of the list", async () => {
  const api = slowApi();
  const { accountId, books } = device([], () => api);
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en" };
  accountId.value = bookworm.id;
  fill(books.form, hare.title, hare.language, "");
  const submitted = books.form.submit();

  api.additions[0]?.({ kind: "confirmed", data: hare });
  await submitted;
  api.lists[0]?.({ kind: "confirmed", data: [fox] });
  await settled();

  expect(books.list.value).toEqual([hare]);
  expect(api.lists).toHaveLength(2);
  api.lists[1]?.({ kind: "confirmed", data: [fox, hare] });
  await settled();
  expect(books.list.value).toEqual([fox, hare]);
});

test("a late answer 'not signed in' to a request for the books does not end a new sign-in of the same account", async () => {
  const api = slowApi();
  const { accountId, books, expired } = device([], () => api);
  accountId.value = bookworm.id;

  // The account signs out and in again while the request is under way.
  accountId.value = null;
  accountId.value = bookworm.id;
  api.lists[0]?.({ kind: "notSignedIn" });
  await settled();

  expect(expired()).toBe(0);
  expect(api.lists).toHaveLength(2);
  api.lists[1]?.({ kind: "confirmed", data: [fox] });
  await settled();
  expect(books.list.value).toEqual([fox]);
});

test("a late answer 'not signed in' to a book does not end a new sign-in of the same account", async () => {
  const api = slowApi();
  const { accountId, books, expired } = device([], () => api);
  accountId.value = bookworm.id;
  fill(books.form, "The Tortoise and the Hare", "en", "");
  const submitted = books.form.submit();

  accountId.value = null;
  accountId.value = bookworm.id;
  api.additions[0]?.({ kind: "notSignedIn" });
  await submitted;

  expect(expired()).toBe(0);
  expect(books.form.failure.value).toBe("tryAgainLater");
  expect(values(books.form)).toEqual(["The Tortoise and the Hare", "en", ""]);
});

test("a book that is confirmed after the sign-in was confirmed once more joins the list", async () => {
  const api = slowApi();
  const { accountId, books } = device([], () => api);
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en" };
  accountId.value = bookworm.id;
  fill(books.form, hare.title, hare.language, "");
  const submitted = books.form.submit();

  accountId.value = null;
  accountId.value = bookworm.id;
  api.additions[0]?.({ kind: "confirmed", data: hare });
  await submitted;

  expect(books.list.value).toEqual([hare]);
  expect(values(books.form)).toEqual(["", "en", ""]);
});

test("a book is not sent before the core server has confirmed the sign-in", async () => {
  const { server, accountId, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "en", "");
  accountId.value = null;

  await books.form.submit();

  expect(server.books).toEqual([fox]);
  expect(books.form.failure.value).toBe("tryAgainLater");
});

test.each(["many", "3.5", "-3", "12 pages", "1e3"])(
  "a page count of '%s' is no whole number: the book is not sent, and the form says so",
  async (pageCount) => {
    const { server, books } = await deviceOfBookworm();
    fill(books.form, "The Tortoise and the Hare", "en", pageCount);

    await books.form.submit();

    expect(server.books).toEqual([fox]);
    expect(books.form.failure.value).toBe("rejectionBookPageCount");
    expect(values(books.form)).toEqual(["The Tortoise and the Hare", "en", pageCount]);
  },
);

test("a page count with spaces around it is sent as its number", async () => {
  const { server, books } = await deviceOfBookworm([]);
  fill(books.form, "The Tortoise and the Hare", "en", " 32 ");

  await books.form.submit();

  expect(server.books).toMatchObject([{ pageCount: 32 }]);
});

test("a book that the core server rejects keeps the form's values and has the message of the code", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "", "en", "");
  server.rejectNextBook("book_title_blank");

  await books.form.submit();

  expect(values(books.form)).toEqual(["", "en", ""]);
  expect(books.form.failure.value).toBe("rejectionBookTitleBlank");
  expect(books.list.value).toEqual([fox]);
});

test("the messages of the form go when it is submitted again", async () => {
  const { server, books } = await deviceOfBookworm();
  server.rejectNextBook("book_title_blank");
  await books.form.submit();
  fill(books.form, "The Tortoise and the Hare", "en", "");
  server.pause();

  expect(books.form.action.value).toBe("addBookAction");
  const submitted = books.form.submit();
  expect(books.form.failure.value).toBeNull();
  expect(books.form.sending.value).toBe(true);
  expect(books.form.action.value).toBe("addBookWaiting");
  server.resume();
  await submitted;

  expect(books.form.sending.value).toBe(false);
  expect(books.form.action.value).toBe("addBookAction");
  expect(books.form.success.value).toBe("bookAdded");
});

test("a book that is answered 'not signed in' ends the sign-in", async () => {
  const { server, books, expired } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "en", "");
  server.endSignIn();

  await books.form.submit();

  expect(expired()).toBe(1);
});

test("a book form that is under way is not sent a second time", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "en", "");
  server.pause();

  const first = books.form.submit();
  const second = books.form.submit();
  server.resume();
  await Promise.all([first, second]);

  expect(server.books).toHaveLength(2);
});

test("a form whose messages are cleared keeps its values", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "fr", "32");
  server.goDown();
  await books.form.submit();

  books.form.clearMessages();

  expect([books.form.failure.value, books.form.success.value]).toEqual([null, null]);
  expect(values(books.form)).toEqual(["The Tortoise and the Hare", "fr", "32"]);
});
