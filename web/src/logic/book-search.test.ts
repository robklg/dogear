import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeBookId, fakeCoreServer, fakeCovers, fakeScheduler, fakeStorage, settled, type FakeCoreServer, type FakeScheduler, type FakeStorage } from "../test/fakes";
import { createBooks, type Books } from "./books";
import type { Account, Answer, BookApi, Candidate, CandidatePage } from "./ports";
import { knownLanguage } from "../mock/language";
import type { LanguageCode } from "./languages";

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

interface Settings {
  readonly languages?: readonly LanguageCode[];
  readonly storage?: FakeStorage;
}

function device(api?: (server: FakeCoreServer) => BookApi, settings: Settings = {}): Device {
  const server = fakeCoreServer([bookworm, storyteller]);
  const scheduler = fakeScheduler();
  const accountId = signal<string | null>(null);
  let expired = 0;
  const books = createBooks({
    api: api?.(server) ?? server,
    storage: settings.storage ?? fakeStorage(),
    scheduler,
    accountId,
    covers: fakeCovers,
    formLanguage: knownLanguage("en"),
    bookLanguages: signal(settings.languages ?? []),
    onNotSignedIn: () => {
      expired += 1;
    },
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });
  return { server, scheduler, accountId, books, expired: () => expired };
}

async function deviceOfBookworm(api?: (server: FakeCoreServer) => BookApi, settings?: Settings): Promise<Device> {
  const made = device(api, settings);
  made.server.holdSignIn(bookworm);
  made.accountId.value = bookworm.id;
  await settled();
  return made;
}

/** A search whose answer arrives when the test says so. */
function slowSearch(server: FakeCoreServer): BookApi & { readonly answers: ((answer: Answer<CandidatePage>) => void)[] } {
  const answers: ((answer: Answer<CandidatePage>) => void)[] = [];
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
  { title: "The Fox and the Crow", author: "Aesop", authors: ["Aesop"], language: knownLanguage("en"), pageCount: 48, otherPageCounts: [52], coverId: "8461797" },
  { title: "The Fox and the Crow", author: "Jean de La Fontaine", authors: ["Jean de La Fontaine"], language: knownLanguage("fr"), otherPageCounts: [] },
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
      language: knownLanguage("en"),
      coverUrl: fakeCovers.ofCandidate("8461797"),
      choice: "chooseCandidateTitleAuthor",
    },
    {
      title: "The Fox and the Crow",
      author: "Jean de La Fontaine",
      language: knownLanguage("fr"),
      coverUrl: null,
      choice: "chooseCandidateTitleAuthor",
    },
  ]);
  expect(books.search.failure.value).toBeNull();
});

test("a candidate without an author has a name of its title alone", async () => {
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    searchBooks: async () =>
      Promise.resolve({ kind: "confirmed", data: { candidates: [{ title: "The Tortoise and the Hare", authors: [], otherPageCounts: [] }], more: false } }),
  }));

  await books.search.find();

  expect(books.search.candidates.value).toEqual([
    { title: "The Tortoise and the Hare", author: null, language: null, coverUrl: null, choice: "chooseCandidateTitle" },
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
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: foxes, more: false } });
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
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: foxes, more: false } });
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

  slow.current?.answers[1]?.({ kind: "confirmed", data: { candidates: [foxes[1]], more: false } });
  await second;
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: foxes, more: false } });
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

const english = knownLanguage("en");
const french = knownLanguage("fr");
const dutch = knownLanguage("nl");

test("SCREEN-016 the picker offers the book languages of the account, or the language of the app while it has none", async () => {
  const none = await deviceOfBookworm();
  const some = await deviceOfBookworm(undefined, { languages: [dutch, french] });

  expect(none.books.search.languageOptions.value).toEqual([english]);
  expect(some.books.search.languageOptions.value).toEqual([dutch, french]);
  expect(some.books.search.language.value).toBeNull();
});

test("SCREEN-016 the device keeps the choice, and a choice that is no option any more is any language", async () => {
  const storage = fakeStorage();
  const first = await deviceOfBookworm(undefined, { languages: [dutch, french], storage });

  first.books.search.chooseLanguage(french);
  const again = await deviceOfBookworm(undefined, { languages: [dutch, french], storage });
  const without = await deviceOfBookworm(undefined, { languages: [dutch], storage });

  expect(again.books.search.language.value).toBe(french);
  expect(without.books.search.language.value).toBeNull();
  again.books.search.chooseLanguage(null);
  expect((await deviceOfBookworm(undefined, { languages: [dutch, french], storage })).books.search.language.value).toBeNull();
});

test("SCREEN-016 a new choice of language searches again from the first page, and sends nothing before a search", async () => {
  const { server, books } = await deviceOfBookworm(undefined, { languages: [english, dutch] });
  books.search.chooseLanguage(dutch);
  expect(server.searchRequests).toEqual([]);
  books.search.changeText("tale");
  await books.search.find();
  expect(server.searchRequests).toEqual([{ text: "tale", language: dutch, page: 1 }]);

  books.search.chooseLanguage(english);
  await settled();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", language: english, page: 1 });
  expect(books.search.candidates.value.every((candidate) => candidate.language === english)).toBe(true);
});

test("SCREEN-017 the chips are the distinct authors, the most frequent first, and a chosen chip searches by that author", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("tale");
  await books.search.find();
  expect(books.search.authorChips.value).toEqual([
    { name: "Anna Tale", pressed: false },
    { name: "Bram Tale", pressed: false },
  ]);

  books.search.chooseAuthor("Bram Tale");
  await settled();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", author: "Bram Tale", page: 1 });
  expect(books.search.authorChips.value).toEqual([{ name: "Bram Tale", pressed: true }]);

  books.search.chooseAuthor("Bram Tale");
  await settled();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", page: 1 });
  expect(books.search.authorChips.value).toHaveLength(2);
});

test("there are at most eight chips", async () => {
  const many = Array.from({ length: 10 }, (_, nth) => ({ title: `Book ${String(nth)}`, authors: [`Author ${String(nth)}`], otherPageCounts: [] }));
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    searchBooks: async () => Promise.resolve({ kind: "confirmed", data: { candidates: many, more: false } }),
  }));
  books.search.changeText("book");

  await books.search.find();

  expect(books.search.authorChips.value).toHaveLength(8);
});

test("a search from the button keeps the language and drops the author", async () => {
  const { server, books } = await deviceOfBookworm(undefined, { languages: [english, dutch] });
  books.search.chooseLanguage(english);
  books.search.changeText("tale");
  await books.search.find();
  books.search.chooseAuthor("Bram Tale");
  await settled();

  await books.search.find();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", language: english, page: 1 });
  expect(books.search.authorChips.value.every(({ pressed }) => !pressed)).toBe(true);
});

test("SCREEN-018 the next page is asked with the same text, language and author, and added to the list", async () => {
  const { server, books } = await deviceOfBookworm(undefined, { languages: [english, dutch] });
  books.search.chooseLanguage(english);
  books.search.changeText("tale");
  await books.search.find();
  expect(books.search.more.value).toBe(true);
  expect(books.search.candidates.value).toHaveLength(5);

  await books.search.loadMore();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", language: english, page: 2 });
  expect(books.search.candidates.value).toHaveLength(7);
  expect(books.search.more.value).toBe(false);
  await books.search.loadMore();
  expect(server.searchRequests).toHaveLength(2);
});

test("SCREEN-018 two presses while a page loads send one request", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm((core) => (slow.current = slowSearch(core)));
  books.search.changeText("tale");
  const finding = books.search.find();
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: foxes, more: true } });
  await finding;

  const one = books.search.loadMore();
  const two = books.search.loadMore();

  expect(slow.current?.answers).toHaveLength(2);
  expect(books.search.loadingMore.value).toBe(true);
  slow.current?.answers[1]?.({ kind: "confirmed", data: { candidates: foxes, more: false } });
  await Promise.all([one, two]);
  expect(books.search.candidates.value).toHaveLength(4);
});

test("an answer to the next page that arrives after a new search is ignored", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm((core) => (slow.current = slowSearch(core)));
  books.search.changeText("tale");
  const finding = books.search.find();
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: foxes, more: true } });
  await finding;
  const loading = books.search.loadMore();
  books.search.changeText("hare");
  const second = books.search.find();
  slow.current?.answers[2]?.({ kind: "confirmed", data: { candidates: [foxes[1]], more: false } });
  await second;

  slow.current?.answers[1]?.({ kind: "confirmed", data: { candidates: foxes, more: true } });
  await loading;

  expect(books.search.candidates.value).toHaveLength(1);
  expect(books.search.more.value).toBe(false);
  expect(books.search.loadingMore.value).toBe(false);
});

test("a failed next page keeps the candidates, tells the failure and is asked again", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("tale");
  await books.search.find();
  server.goDown();

  await books.search.loadMore();

  expect(books.search.candidates.value).toHaveLength(5);
  expect(books.search.moreFailure.value).toBe("tryAgainLater");
  expect(books.search.more.value).toBe(true);
  server.comeUp();
  await books.search.loadMore();
  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", page: 2 });
  expect(books.search.candidates.value).toHaveLength(10);
  expect(books.search.moreFailure.value).toBeNull();
});

test("the rejections of a page and of an author have messages", async () => {
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    searchBooks: async () => Promise.resolve({ kind: "rejected", code: "book_search_author_too_long" }),
  }));
  books.search.changeText("tale");

  await books.search.find();

  expect(books.search.failure.value).toBe("rejectionBookSearchAuthorTooLong");
});

test("SCREEN-016 a new choice of language keeps the chosen author, and the chip stays pressed when no candidate has that author", async () => {
  const sent: unknown[] = [];
  const { books } = await deviceOfBookworm(
    (core) => ({
      ...core,
      searchBooks: async (request) => {
        sent.push(request);
        return request.language === dutch
          ? Promise.resolve({ kind: "confirmed", data: { candidates: [], more: false } })
          : core.searchBooks(request);
      },
    }),
    { languages: [english, dutch] },
  );
  books.search.changeText("tale");
  await books.search.find();
  books.search.chooseAuthor("Bram Tale");
  await settled();

  books.search.chooseLanguage(dutch);
  await settled();

  expect(sent.at(-1)).toEqual({ text: "tale", language: dutch, author: "Bram Tale", page: 1 });
  expect(books.search.authorChips.value).toEqual([{ name: "Bram Tale", pressed: true }]);
  books.search.chooseAuthor("Bram Tale");
  await settled();
  expect(sent.at(-1)).toEqual({ text: "tale", language: dutch, page: 1 });
});

test("SCREEN-016 a new choice of language searches the trimmed text of the field, and sends nothing when the field is blank", async () => {
  const { server, books } = await deviceOfBookworm(undefined, { languages: [english, dutch] });
  books.search.changeText("tale");
  await books.search.find();

  books.search.changeText("  fox ");
  books.search.chooseLanguage(dutch);
  await settled();
  expect(server.searchRequests.at(-1)).toEqual({ text: "fox", language: dutch, page: 1 });

  const sent = server.searchRequests.length;
  books.search.changeText("   ");
  books.search.chooseLanguage(english);
  await settled();
  expect(server.searchRequests).toHaveLength(sent);
});

test("SCREEN-018 the next page and an author chip keep the text of the last search, not the field", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("tale");
  await books.search.find();

  books.search.changeText("fox");
  await books.search.loadMore();
  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", page: 2 });
  books.search.chooseAuthor("Anna Tale");
  await settled();
  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", author: "Anna Tale", page: 1 });
});

test("SCREEN-018 'book not found' does not show while a next page exists, and shows when the last page leaves nothing", async () => {
  let page = 0;
  const { books } = await deviceOfBookworm((core) => ({
    ...core,
    searchBooks: async () => {
      page += 1;
      return Promise.resolve({ kind: "confirmed", data: { candidates: [], more: page < 2 } });
    },
  }));
  books.search.changeText("tale");

  await books.search.find();

  expect(books.search.failure.value).toBeNull();
  expect(books.search.more.value).toBe(true);
  await books.search.loadMore();
  expect(books.search.failure.value).toBe("bookNotFound");
});

test("SCREEN-018 a page that arrives clears the failure", async () => {
  let page = 0;
  const { books } = await deviceOfBookworm((core) => ({
    ...core,
    searchBooks: async () => {
      page += 1;
      return page === 1
        ? Promise.resolve({ kind: "confirmed", data: { candidates: [], more: true } })
        : Promise.resolve({ kind: "confirmed", data: { candidates: foxes, more: false } });
    },
  }));
  books.search.changeText("tale");
  await books.search.find();

  await books.search.loadMore();

  expect(books.search.candidates.value.length).toBeGreaterThan(0);
  expect(books.search.failure.value).toBeNull();
});
