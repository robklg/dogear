import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeBookId, fakeCoreServer, fakeCovers, fakeScheduler, fakeStorage, settled, type FakeCoreServer, type FakeScheduler } from "../test/fakes";
import { createBooks, type Books } from "./books";
import type { Account, Answer, BookApi, Candidate } from "./ports";
import { knownLanguage } from "../mock/language";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [] };
const storyteller: Account = { id: "00000000-0000-4000-8000-00000000000c", name: "storyteller", role: "parent", bookLanguages: [] };

interface Device {
  readonly server: FakeCoreServer;
  readonly scheduler: FakeScheduler;
  readonly accountId: Signal<string | null>;
  readonly books: Books;
  /** How often the core server answered a request with "not signed in". */
  readonly expired: () => number;
}

function device(api?: (server: FakeCoreServer) => BookApi): Device {
  const server = fakeCoreServer([bookworm, storyteller]);
  const scheduler = fakeScheduler();
  const accountId = signal<string | null>(null);
  let expired = 0;
  const books = createBooks({
    api: api?.(server) ?? server,
    storage: fakeStorage(),
    scheduler,
    accountId,
    covers: fakeCovers,
    formLanguage: knownLanguage("en"),
    bookLanguages: signal([]),
    onNotSignedIn: () => {
      expired += 1;
    },
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });
  return { server, scheduler, accountId, books, expired: () => expired };
}

async function deviceOfBookworm(api?: (server: FakeCoreServer) => BookApi): Promise<Device> {
  const made = device(api);
  made.server.holdSignIn(bookworm);
  made.accountId.value = bookworm.id;
  await settled();
  return made;
}

/** A search whose answer arrives when the test says so. */
function slowSearch(server: FakeCoreServer): BookApi & { readonly answers: ((answer: Answer<readonly Candidate[]>) => void)[] } {
  const answers: ((answer: Answer<readonly Candidate[]>) => void)[] = [];
  return {
    ...server,
    answers,
    searchBooks: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  };
}

const foxes = [
  { title: "The Fox and the Crow", author: "Aesop", language: knownLanguage("en"), pageCount: 48, otherPageCounts: [52], coverId: "8461797" },
  { title: "The Fox and the Crow", author: "Jean de La Fontaine", language: knownLanguage("fr"), otherPageCounts: [] },
] as const satisfies readonly Candidate[];

test("a search shows the candidates with their covers, and a name that tells two editions apart", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("fox");

  await books.search.find();

  expect(server.searches).toEqual(["fox"]);
  expect(books.search.candidates.value).toEqual([
    {
      title: "The Fox and the Crow",
      author: "Aesop",
      coverUrl: fakeCovers.ofCandidate("8461797"),
      choice: "chooseCandidateTitleAuthor",
    },
    { title: "The Fox and the Crow", author: "Jean de La Fontaine", coverUrl: null, choice: "chooseCandidateTitleAuthor" },
  ]);
  expect(books.search.failure.value).toBeNull();
});

test("a candidate without an author has a name of its title alone", async () => {
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    searchBooks: async () =>
      Promise.resolve({ kind: "confirmed", data: [{ title: "The Tortoise and the Hare", otherPageCounts: [] }] }),
  }));

  await books.search.find();

  expect(books.search.candidates.value).toEqual([
    { title: "The Tortoise and the Hare", author: null, coverUrl: null, choice: "chooseCandidateTitle" },
  ]);
});

test("a search without a match says so and offers no candidates", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("a book that nobody wrote");

  await books.search.find();

  expect(books.search.candidates.value).toEqual([]);
  expect(books.search.failure.value).toBe("bookNotFound");
});

test("an outage of the catalogue is told with the advice to add the book by hand", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("outage");

  await books.search.find();

  expect(books.search.failure.value).toBe("rejectionBookCatalogueUnavailable");
  expect(books.search.candidates.value).toEqual([]);
});

test("a blank search and a search that is too long are told with the message of their code", async () => {
  const { books } = await deviceOfBookworm();

  await books.search.find();
  expect(books.search.failure.value).toBe("rejectionBookSearchBlank");

  books.search.changeText("a".repeat(201));
  await books.search.find();
  expect(books.search.failure.value).toBe("rejectionBookSearchTooLong");
});

test("a search that the core server does not answer is told, and is sent once and never repeated", async () => {
  const { server, scheduler, books } = await deviceOfBookworm();
  books.search.changeText("fox");
  server.goDown();

  await books.search.find();
  await settled();

  expect(books.search.failure.value).toBe("tryAgainLater");
  expect(books.search.text.value).toBe("fox");
  expect(scheduler.delays()).toEqual([]);
  server.comeUp();
  await books.wake();
  expect(server.searches).toEqual([]);
});

test("a search waits for its answer, says so on its button, and a second press sends nothing", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm((server) => (slow.current = slowSearch(server)));
  books.search.changeText("fox");
  expect(books.search.action.value).toBe("findBookAction");

  const finding = books.search.find();
  void books.search.find();

  expect(books.search.searching.value).toBe(true);
  expect(books.search.action.value).toBe("findBookWaiting");
  expect(slow.current?.answers).toHaveLength(1);
  slow.current?.answers[0]?.({ kind: "confirmed", data: foxes });
  await finding;
  expect(books.search.searching.value).toBe(false);
  expect(books.search.candidates.value).toHaveLength(2);
});

test("nothing is sent before the core server has confirmed the sign-in", async () => {
  const { server, books } = device();
  books.search.changeText("fox");

  await books.search.find();

  expect(server.searches).toEqual([]);
  expect(books.search.failure.value).toBe("tryAgainLater");
});

test("a new search replaces the candidates and the message of the earlier one", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("fox");
  await books.search.find();
  books.search.changeText("nobody");
  await books.search.find();
  expect(books.search.failure.value).toBe("bookNotFound");

  books.search.changeText("hare");
  await books.search.find();

  expect(books.search.failure.value).toBeNull();
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual(["The Tortoise and the Hare"]);
});

test("SCREEN-006 choosing a candidate fills the form and keeps the candidates and the search text", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("fox");
  await books.search.find();

  books.search.choose(0);

  expect([books.form.title.value, books.form.author.value, books.form.pageCount.value]).toEqual([
    "The Fox and the Crow",
    "Aesop",
    "48",
  ]);
  expect(books.form.pageCountChoices.value).toEqual([48, 52]);
  expect(books.form.coverUrl.value).toBe(fakeCovers.ofCandidate("8461797"));
  expect(books.form.success.value).toBe("bookFilled");
  expect(books.search.text.value).toBe("fox");
  expect(books.search.candidates.value).toHaveLength(2);
});

test("a choice of a place that the list does not have changes nothing", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("fox");
  await books.search.find();

  books.search.choose(7);

  expect(books.form.title.value).toBe("");
  expect(books.search.candidates.value).toHaveLength(2);
});

test("an added book empties the search as well as the form", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("hare");
  await books.search.find();
  books.search.choose(0);

  await books.form.submit();

  expect(books.search.text.value).toBe("");
  expect(books.search.candidates.value).toEqual([]);
  expect(books.search.failure.value).toBeNull();
  expect(books.list.value.map((book) => book.id)).toEqual([fakeBookId(1)]);
});

test("a late answer does not reach the form of another account", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { server, accountId, books } = await deviceOfBookworm((core) => (slow.current = slowSearch(core)));
  books.search.changeText("fox");
  const finding = books.search.find();

  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;
  slow.current?.answers[0]?.({ kind: "confirmed", data: foxes });
  await finding;

  expect(books.search.candidates.value).toEqual([]);
  expect(books.search.searching.value).toBe(false);
  expect(books.search.text.value).toBe("");
});

test("the account that signed in again may search while an answer of its earlier sign-in is on its way", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { server, accountId, books } = await deviceOfBookworm((core) => (slow.current = slowSearch(core)));
  books.search.changeText("fox");
  const first = books.search.find();
  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;
  books.search.changeText("hare");
  const second = books.search.find();

  slow.current?.answers[1]?.({ kind: "confirmed", data: [foxes[1]] });
  await second;
  slow.current?.answers[0]?.({ kind: "confirmed", data: foxes });
  await first;

  expect(books.search.candidates.value).toHaveLength(1);
  expect(books.search.searching.value).toBe(false);
});

test("an answer 'not signed in' ends the sign-in, unless the sign-in changed meanwhile", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { accountId, books, expired } = await deviceOfBookworm((core) => (slow.current = slowSearch(core)));
  books.search.changeText("fox");
  const finding = books.search.find();
  slow.current?.answers[0]?.({ kind: "notSignedIn" });
  await finding;
  expect(expired()).toBe(1);

  const stale = books.search.find();
  accountId.value = null;
  accountId.value = bookworm.id;
  slow.current?.answers[1]?.({ kind: "notSignedIn" });
  await stale;

  expect(expired()).toBe(1);
});

test("the messages of a search are forgotten when the reader leaves the screen", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("nobody");
  await books.search.find();

  books.search.clearMessages();

  expect(books.search.failure.value).toBeNull();
});
