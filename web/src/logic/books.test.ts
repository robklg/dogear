import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import {
  fakeBookId,
  fakeClock,
  fakeCoreServer,
  fakeCovers, fakePhotoScaler,
  fakeScheduler,
  fakeStorage,
  settled,
  type FakeCoreServer,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { createBooks, type BookForm, type Books } from "./books";
import type { LanguageCode } from "./languages";
import type { Account, Answer, Book, BookApi, Candidate, CandidatePage, NewBook } from "./ports";
import { knownLanguage } from "../mock/language";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: ["comprehension"] };
const storyteller: Account = {
  tier: "navigator",
  goals: [],
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "parent",
  bookLanguages: [],
};
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), pageCount: 48, hasCover: false };

interface Device {
  readonly server: FakeCoreServer;
  readonly scheduler: FakeScheduler;
  readonly storage: FakeStorage;
  readonly accountId: Signal<string | null>;
  readonly books: Books;
  /** How often the core server answered a request with "not signed in". */
  readonly expired: () => number;
}

function device(householdBooks: readonly Book[] = [fox], api?: (server: FakeCoreServer) => BookApi): Device {
  const server = fakeCoreServer([bookworm, storyteller], householdBooks);
  const scheduler = fakeScheduler();
  const storage = fakeStorage();
  const accountId = signal<string | null>(null);
  let expired = 0;
  const books = createBooks({
    api: api?.(server) ?? server,
    storage,
    clock: fakeClock(),
    scheduler,
    accountId,
    shownAccountId: accountId,
    unanswered: signal(false),
    keepCovers: () => undefined,
    keptCovers: signal(new Set<string>()),
    signedOut: signal(false),
    covers: fakeCovers,
        photos: fakePhotoScaler(),
    formLanguage: signal(knownLanguage("en")),
    bookLanguages: signal([knownLanguage("en"), knownLanguage("fr"), knownLanguage("de")]),
    onNotSignedIn: () => {
      expired += 1;
    },
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });
  return { server, scheduler, storage, accountId, books, expired: () => expired };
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
    searchBooks: async () => Promise.resolve({ kind: "confirmed", data: { candidates: [], more: false } }),
    recognisePhoto: async () => Promise.resolve({ kind: "unreachable" }),
    recogniseText: async () => Promise.resolve({ kind: "unreachable" }),
    deleteBook: async () => Promise.resolve({ kind: "unreachable" }),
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
  form.changeLanguage(knownLanguage(language));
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

test("a household without books is empty, and says nothing else", async () => {
  const { books } = await deviceOfBookworm([]);

  expect(books.empty.value).toBe(true);
  expect(books.notice.value).toBeNull();
  expect(books.current.value).toBeNull();
});

test("while the books are not known the household is not empty", async () => {
  const { server, accountId, books } = device();
  server.holdSignIn(bookworm);
  server.goDown();

  accountId.value = bookworm.id;
  expect(books.empty.value).toBe(false);
  await settled();

  expect(books.empty.value).toBe(false);
  expect(books.notice.value).toBe("booksUnreachable");
});

test("SCREEN-010 the current book is the book added last, and a chosen book replaces it", async () => {
  const hare: Book = { id: fakeBookId(2), title: "The Hare and the Tortoise", language: knownLanguage("en"), hasCover: false };
  const { books } = await deviceOfBookworm([fox, hare]);

  expect(books.current.value).toEqual(hare);
  expect(books.others.value).toEqual([fox]);

  books.choose(fox.id);

  expect(books.current.value).toEqual(fox);
  expect(books.others.value).toEqual([hare]);
});

test("an added book is the current book, also when the reader had chosen another", async () => {
  const { books } = await deviceOfBookworm();
  books.choose(fox.id);
  fill(books.form, "The Owl and the Pussycat", "en", "32");

  await books.form.submit();

  expect(books.current.value?.title).toBe("The Owl and the Pussycat");
  expect(books.others.value).toEqual([fox]);
});

test("a book that was not added is not the current book", async () => {
  const { server, books } = await deviceOfBookworm();
  server.goDown();
  fill(books.form, "The Owl and the Pussycat", "en", "32");

  await books.form.submit();

  expect(books.current.value).toEqual(fox);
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
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: false };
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
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    accountId: signal(null),
    shownAccountId: signal(null),
    unanswered: signal(false),
    keepCovers: () => undefined,
    keptCovers: signal(new Set<string>()),
    signedOut: signal(false),
    covers: fakeCovers,
        photos: fakePhotoScaler(),
    formLanguage: signal(knownLanguage("nl")),
    bookLanguages: signal([]),
    onNotSignedIn: () => undefined,
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });

  expect(values(books.form)).toEqual(["", "nl", ""]);
});

/** The form of an account without book languages, whose app language the test changes. */
function formInAppLanguage(): { readonly formLanguage: Signal<LanguageCode>; readonly books: Books } {
  const formLanguage = signal(knownLanguage("en"));
  const books = createBooks({
    api: fakeCoreServer([bookworm]),
    storage: fakeStorage(),
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    accountId: signal(null),
    shownAccountId: signal(null),
    unanswered: signal(false),
    keepCovers: () => undefined,
    keptCovers: signal(new Set<string>()),
    signedOut: signal(false),
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    formLanguage,
    bookLanguages: signal([]),
    onNotSignedIn: () => undefined,
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });
  return { formLanguage, books };
}

function candidateIn(language: "en" | "nl"): Candidate {
  return { title: "The Fox and the Crow", authors: [], otherPageCounts: [], language: knownLanguage(language) };
}

test("SCREEN-014 the language that a candidate filled in stays when the app language changes", () => {
  const { formLanguage, books } = formInAppLanguage();
  books.form.fillFrom(candidateIn("en"));

  formLanguage.value = knownLanguage("nl");

  expect(books.form.language.value).toBe("en");
  expect(books.form.languages.value).toEqual(["nl", "en"]);
});

test("SCREEN-014 the form offers no language twice", () => {
  const { formLanguage, books } = formInAppLanguage();
  books.form.fillFrom(candidateIn("nl"));

  formLanguage.value = knownLanguage("nl");

  expect(books.form.languages.value).toEqual(["nl"]);
});

test("an added book joins the list, and the form is emptied and says so", async () => {
  const { server, books } = await deviceOfBookworm();
  fill(books.form, "The Tortoise and the Hare", "fr", "32");

  await books.form.submit();

  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("fr"), pageCount: 32, hasCover: false };
  expect(server.books).toEqual([fox, hare]);
  expect(books.list.value).toEqual([fox, hare]);
  expect(values(books.form)).toEqual(["", "en", ""]);
  expect(books.added.value).toBe("bookAdded");
  expect(books.form.failure.value).toBeNull();
});

test("a page count that is left empty is not sent", async () => {
  const { server, books } = await deviceOfBookworm([]);
  fill(books.form, "The Tortoise and the Hare", "en", " ");

  await books.form.submit();

  expect(server.books).toEqual([
    { id: fakeBookId(1), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: false },
  ]);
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
    searchBooks: async (search) => core.searchBooks(search),
    recognisePhoto: async (photo) => core.recognisePhoto(photo),
    recogniseText: async (text) => core.recogniseText(text),
    deleteBook: async (bookId) => core.deleteBook(bookId),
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
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: false };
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
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: false };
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
  expect(books.added.value).toBe("bookAdded");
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

const foxOfAesop: Candidate = {
  title: "The Fox and the Crow",
  author: "Aesop",
  authors: ["Aesop"],
  language: knownLanguage("en"),
  pageCount: 48,
  otherPageCounts: [52],
  coverId: "8461797",
};
const foxOfLaFontaine: Candidate = {
  title: "The Fox and the Crow",
  author: "Jean de La Fontaine",
  authors: ["Jean de La Fontaine"],
  language: knownLanguage("fr"),
  otherPageCounts: [],
};

test("SCREEN-006 a candidate fills the title, the author, the language and the page count of the form", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;

  form.fillFrom(foxOfAesop);

  expect(values(form)).toEqual(["The Fox and the Crow", "en", "48"]);
  expect(form.author.value).toBe("Aesop");
  expect(form.success.value).toBe("bookFilled");
  expect(form.failure.value).toBeNull();
});

test("SCREEN-006 what the catalogue does not know stays as the reader had it", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  fill(form, "A fox", "de", "99");
  form.changeAuthor("Someone");

  form.fillFrom({ title: "The Fox and the Crow", authors: [], otherPageCounts: [] });

  expect(values(form)).toEqual(["The Fox and the Crow", "de", "99"]);
  expect(form.author.value).toBe("Someone");
});

test("SCREEN-006 a language that the account lacks is offered for the book of the candidate, and every value can be changed", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;

  form.fillFrom({ ...foxOfAesop, language: knownLanguage("es") });
  expect(form.language.value).toBe("es");
  expect(form.languages.value).toEqual(["en", "fr", "de", "es"]);

  form.changeTitle("The Tortoise and the Hare");
  form.changeAuthor("");
  form.changeLanguage(knownLanguage("en"));
  form.changePageCount("32");

  expect(values(form)).toEqual(["The Tortoise and the Hare", "en", "32"]);
  expect(form.author.value).toBe("");
});
test("SCREEN-006 a candidate gives the form its cover, and the reader can leave the cover out", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  expect(form.coverUrl.value).toBeNull();

  form.fillFrom(foxOfAesop);
  expect(form.coverUrl.value).toBe(fakeCovers.ofCandidate("8461797"));

  form.leaveOutCover();
  expect(form.coverUrl.value).toBeNull();
  expect(values(form)).toEqual(["The Fox and the Crow", "en", "48"]);
});

test("SCREEN-006 a new candidate replaces the cover and the page count choices of the earlier one", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  form.fillFrom(foxOfAesop);
  expect(form.pageCountChoices.value).toEqual([48, 52]);

  form.fillFrom(foxOfLaFontaine);

  expect(form.coverUrl.value).toBeNull();
  expect(form.pageCountChoices.value).toEqual([]);
  // The page count was that of the earlier candidate, not of this one.
  expect(values(form)).toEqual(["The Fox and the Crow", "fr", ""]);
});

test("SCREEN-006 a new candidate brings back what the reader typed, not what the earlier candidate filled in", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  fill(form, "A fox", "de", "99");
  form.changeAuthor("Someone");
  form.fillFrom(foxOfAesop);
  form.choosePageCount(52);

  form.fillFrom({ title: "The Tortoise and the Hare", authors: [], otherPageCounts: [] });

  expect(values(form)).toEqual(["The Tortoise and the Hare", "de", "99"]);
  expect(form.author.value).toBe("Someone");
});

test("SCREEN-006 after a book is added, a candidate brings back nothing that was typed for that book", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  fill(form, "A fox", "de", "99");
  form.changeAuthor("Someone");
  await form.submit();

  form.fillFrom({ title: "The Tortoise and the Hare", authors: [], otherPageCounts: [] });

  expect(values(form)).toEqual(["The Tortoise and the Hare", "en", ""]);
  expect(form.author.value).toBe("");
});

test("the page counts of all editions are offered once, the smallest first, only when another edition has one", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;

  form.fillFrom({ title: "x", authors: [], pageCount: 60, otherPageCounts: [] });
  expect(form.pageCountChoices.value).toEqual([]);

  form.fillFrom({ title: "x", authors: [], pageCount: 60, otherPageCounts: [52, 60, 48] });
  expect(form.pageCountChoices.value).toEqual([48, 52, 60]);

  form.fillFrom({ title: "x", authors: [], otherPageCounts: [52, 48] });
  expect(form.pageCountChoices.value).toEqual([48, 52]);
  expect(form.pageCount.value).toBe("");
});

test("a page count choice fills the page count, and the reader can still type", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  form.fillFrom(foxOfAesop);

  form.choosePageCount(52);
  expect(form.pageCount.value).toBe("52");

  form.changePageCount("50");
  expect(form.pageCount.value).toBe("50");
  expect(form.pageCountChoices.value).toEqual([48, 52]);
});

test("each choice of a candidate counts, so a screen can move the focus", async () => {
  const { books } = await deviceOfBookworm();
  const { form } = books;
  expect(form.fills.value).toBe(0);

  form.fillFrom(foxOfAesop);
  form.fillFrom(foxOfAesop);

  expect(form.fills.value).toBe(2);
});

test("SCREEN-006 a book is added with its author and the cover of its candidate, and the form is emptied", async () => {
  const { server, books } = await deviceOfBookworm([]);
  const { form } = books;
  form.fillFrom(foxOfAesop);

  await form.submit();

  expect(server.books).toEqual([
    {
      id: fakeBookId(1),
      title: "The Fox and the Crow",
      language: knownLanguage("en"),
      author: "Aesop",
      pageCount: 48,
      hasCover: true,
    },
  ]);
  expect(values(form)).toEqual(["", "en", ""]);
  expect(form.author.value).toBe("");
  expect(form.coverUrl.value).toBeNull();
  expect(form.pageCountChoices.value).toEqual([]);
});

test("a book without an author and a book whose cover is left out are added without them", async () => {
  const { server, books } = await deviceOfBookworm([]);
  const { form } = books;
  form.fillFrom(foxOfAesop);
  form.changeAuthor("   ");
  form.leaveOutCover();

  await form.submit();

  expect(server.books[0]).toEqual({
    id: fakeBookId(1),
    title: "The Fox and the Crow",
    language: knownLanguage("en"),
    pageCount: 48,
    hasCover: false,
  });
});

test("a book that was not added keeps its author and its cover", async () => {
  const { server, books } = await deviceOfBookworm();
  const { form } = books;
  form.fillFrom(foxOfAesop);
  server.goDown();

  await form.submit();

  expect(form.author.value).toBe("Aesop");
  expect(form.coverUrl.value).toBe(fakeCovers.ofCandidate("8461797"));
  expect(form.pageCountChoices.value).toEqual([48, 52]);
});

test("SCREEN-006 what a reader chooses while a book is being added stays when the book is added", async () => {
  const { server, books } = await deviceOfBookworm([]);
  const { form, search } = books;
  fill(form, "The Tortoise and the Hare", "de", "32");
  form.changeAuthor("Someone");
  server.pause();
  const submitted = form.submit();

  search.changeText("crow");
  form.fillFrom({ title: "The Fox and the Crow", authors: [], otherPageCounts: [48, 52], coverId: "8461797" });
  server.resume();
  await submitted;

  expect(books.list.value.map((book) => book.title)).toEqual(["The Tortoise and the Hare"]);
  // What was typed for the first book is not brought back for the second.
  expect(values(form)).toEqual(["The Fox and the Crow", "en", ""]);
  expect(form.author.value).toBe("");
  expect(form.coverUrl.value).toBe(fakeCovers.ofCandidate("8461797"));
  expect(form.pageCountChoices.value).toEqual([48, 52]);
  expect(search.text.value).toBe("crow");
  expect(books.added.value).toBe("bookAdded");
});

test("SCREEN-006 what a reader typed for a book that was not added comes back after another candidate", async () => {
  const { server, books } = await deviceOfBookworm();
  const { form } = books;
  fill(form, "A fox", "de", "99");
  server.goDown();
  await form.submit();

  form.fillFrom({ title: "The Fox and the Crow", authors: [], otherPageCounts: [] });

  expect(values(form)).toEqual(["The Fox and the Crow", "de", "99"]);
});

/** A parent's device: the fox is bookworm's book. */
async function deviceOfStoryteller(householdBooks: readonly Book[] = [fox]): Promise<Device> {
  const made = device(householdBooks);
  for (const book of householdBooks) {
    made.server.giveBook(book.id, bookworm);
  }
  made.server.holdSignIn(storyteller);
  made.accountId.value = storyteller.id;
  await settled();
  return made;
}

test("BOOK-018 the books say whose book it is for a book of another account only", async () => {
  const { books } = await deviceOfStoryteller();
  fill(books.form, "The Owl", "en", "");

  await books.form.submit();

  expect(books.belongsTo(fox.id)).toEqual(["bookworm"]);
  expect(books.belongsTo(books.current.value?.id ?? "")).toBeNull();
  expect(books.belongsTo(fakeBookId(9))).toBeNull();
});

test("SCREEN-097 a book of another account fills the form with its properties and its cover", async () => {
  const theirs: Book = { ...fox, author: "Aesop", language: knownLanguage("es"), hasCover: true };
  const { books } = await deviceOfStoryteller([theirs]);
  const { form } = books;

  books.addAsOwn(theirs.id);

  expect(values(form)).toEqual(["The Fox and the Crow", "es", "48"]);
  expect(form.author.value).toBe("Aesop");
  expect(form.languages.value).toContain("es");
  expect(form.coverUrl.value).toBe(fakeCovers.ofBook(theirs.id));
});

test("SCREEN-097 what a book lacks is empty, never what was typed for another book", async () => {
  const bare: Book = { id: fox.id, title: fox.title, language: fox.language, hasCover: false };
  const { books } = await deviceOfStoryteller([bare]);
  const { form } = books;
  fill(form, "The Hare", "fr", "99");
  form.changeAuthor("Someone");

  books.addAsOwn(bare.id);

  expect(values(form)).toEqual(["The Fox and the Crow", "en", ""]);
  expect(form.author.value).toBe("");
  expect(form.coverUrl.value).toBeNull();
});

test("SCREEN-097 the copy is added with the cover of the book, which can be left out, and another candidate takes it away", async () => {
  const theirs: Book = { ...fox, hasCover: true };
  const { server, books } = await deviceOfStoryteller([theirs]);
  const sent: NewBook[] = [];
  const add = server.addBook;
  server.addBook = async (book) => {
    sent.push(book);
    return add(book);
  };
  const { form } = books;

  books.addAsOwn(theirs.id);
  form.fillFrom(foxOfAesop);
  expect(form.coverUrl.value).toBe(fakeCovers.ofCandidate("8461797"));
  books.addAsOwn(theirs.id);
  form.leaveOutCover();
  expect(form.coverUrl.value).toBeNull();

  books.addAsOwn(theirs.id);
  server.goDown();
  await form.submit();
  expect(values(form)).toEqual(["The Fox and the Crow", "en", "48"]);
  expect(form.coverUrl.value).toBe(fakeCovers.ofBook(theirs.id));
  server.comeUp();
  await form.submit();

  expect(sent.at(-1)).toEqual({ title: fox.title, language: fox.language, pageCount: 48, coverOfBook: theirs.id });
  expect(books.current.value).toMatchObject({ title: fox.title, hasCover: true });
  expect(books.current.value?.id).not.toBe(theirs.id);
  expect(books.belongsTo(books.current.value?.id ?? "")).toBeNull();
  expect(form.coverUrl.value).toBeNull();
});

test("a search that is under way when a book is added gives its candidates", async () => {
  const api = slowApi();
  const answers: ((answer: Answer<CandidatePage>) => void)[] = [];
  const { accountId, books } = device([], () => ({
    ...api,
    searchBooks: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  }));
  accountId.value = bookworm.id;
  fill(books.form, fox.title, "en", "");
  const submitted = books.form.submit();
  books.search.changeText("hare");
  const searched = books.search.find();

  api.additions[0]?.({ kind: "confirmed", data: fox });
  await submitted;
  answers[0]?.({ kind: "confirmed", data: { candidates: [foxOfAesop], more: false } });
  await searched;

  expect(values(books.form)).toEqual(["", "en", ""]);
  expect(books.search.text.value).toBe("hare");
  expect(books.search.candidates.value).toHaveLength(1);
});

test("a rejected author is told with the message of its code", async () => {
  const { books } = await deviceOfBookworm();
  books.form.changeTitle("x");
  books.form.changeAuthor("a".repeat(201));

  await books.form.submit();

  expect(books.form.failure.value).toBe("rejectionBookAuthorTooLong");
});

test("the author, the cover and the choices are forgotten when another account signs in", async () => {
  const { server, accountId, books } = await deviceOfBookworm();
  books.form.fillFrom(foxOfAesop);

  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;

  expect(books.form.author.value).toBe("");
  expect(books.form.coverUrl.value).toBeNull();
  expect(books.form.pageCountChoices.value).toEqual([]);
  expect(books.form.success.value).toBeNull();
});

test("SCREEN-007 the cover of a book is known by its identifier when the book has one", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: true };
  const { books } = await deviceOfBookworm([fox, hare]);

  expect(books.coverOf(hare.id)).toBe(fakeCovers.ofBook(hare.id));
  expect(books.coverOf(fox.id)).toBeNull();
  expect(books.coverOf(fakeBookId(9))).toBeNull();
  expect(books.coverOf(null)).toBeNull();
});
