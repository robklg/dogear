import { signal, type Signal } from "@preact/signals";
import { expect, test } from "vitest";

import {
  fakeBookId,
  fakeClock,
  fakeCoreServer,
  fakeCovers,
  fakePhotoScaler,
  fakeScheduler,
  fakeStorage,
  settled,
  type FakeClock,
  type FakeCoreServer,
  type FakePhotoScaler,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { createBooks, type Books } from "./books";
import { SEARCH_KEY, SEARCH_LANGUAGE_KEY } from "./book-search";
import { takeFaults } from "./faults";
import type {
  Account,
  Answer,
  BookApi,
  Candidate,
  CandidatePage,
  Recognition,
} from "./ports";
import { knownLanguage } from "../mock/language";
import type { LanguageCode } from "./languages";

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const storyteller: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "storyteller",
  role: "parent",
  bookLanguages: [],
  tier: "navigator",
  goals: [],
};

interface Device {
  readonly server: FakeCoreServer;
  readonly scheduler: FakeScheduler;
  readonly accountId: Signal<string | null>;
  /** Whether the core server confirmed that nobody is signed in. */
  readonly signedOut: Signal<boolean>;
  readonly books: Books;
  readonly photos: FakePhotoScaler;
  readonly clock: FakeClock;
  readonly storage: FakeStorage;
  /** How often the core server answered a request with "not signed in". */
  readonly expired: () => number;
}

interface Settings {
  readonly languages?: readonly LanguageCode[];
  readonly storage?: FakeStorage;
  readonly clock?: FakeClock;
}

function device(
  api?: (server: FakeCoreServer) => BookApi,
  settings: Settings = {},
): Device {
  const server = fakeCoreServer([bookworm, storyteller]);
  const scheduler = fakeScheduler();
  const accountId = signal<string | null>(null);
  const photos = fakePhotoScaler();
  let expired = 0;
  const storage = settings.storage ?? fakeStorage();
  const clock = settings.clock ?? fakeClock();
  const signedOut = signal(false);
  const books = createBooks({
    api: api?.(server) ?? server,
    storage,
    clock,
    scheduler,
    accountId,
    shownAccountId: accountId,
    unanswered: signal(false),
    keepCovers: () => undefined,
    keptCovers: signal(new Set<string>()),
    signedOut,
    covers: fakeCovers,
    photos,
    formLanguage: signal(knownLanguage("en")),
    bookLanguages: signal(settings.languages ?? []),
    onNotSignedIn: () => {
      expired += 1;
    },
    onCandidateChosen: () => undefined,
    onBookAdded: () => undefined,
  });
  return {
    server,
    scheduler,
    accountId,
    signedOut,
    books,
    photos,
    clock,
    storage,
    expired: () => expired,
  };
}

async function deviceOfBookworm(
  api?: (server: FakeCoreServer) => BookApi,
  settings?: Settings,
): Promise<Device> {
  const made = device(api, settings);
  made.server.holdSignIn(bookworm);
  made.accountId.value = bookworm.id;
  await settled();
  return made;
}

/** A search whose answer arrives when the test says so. */
function slowSearch(
  server: FakeCoreServer,
): BookApi & { readonly answers: ((answer: Answer<CandidatePage>) => void)[] } {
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
  {
    title: "The Fox and the Crow",
    author: "Aesop",
    authors: ["Aesop"],
    language: knownLanguage("en"),
    pageCount: 48,
    otherPageCounts: [52],
    coverId: "8461797",
  },
  {
    title: "The Fox and the Crow",
    author: "Jean de La Fontaine",
    authors: ["Jean de La Fontaine"],
    language: knownLanguage("fr"),
    otherPageCounts: [],
  },
] as const satisfies readonly Candidate[];

test("a search shows the candidates with their covers, and a name that tells two editions apart", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("fox");

  await books.search.find();

  expect(server.searches).toEqual(["fox"]);
  expect(books.search.candidates.value).toEqual([
    {
      title: "The Fox and the Crow",
      translator: null,
      publisher: "Athenaeum",
      year: 2012,
      edition: "Athenaeum · 2012",
      author: "Aesop",
      language: knownLanguage("en"),
      coverUrl: fakeCovers.ofCandidate("8461797"),
      choice: "chooseCandidateTitleAuthor",
    },
    {
      title: "The Fox and the Crow",
      translator: null,
      publisher: null,
      year: 1668,
      edition: "1668",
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
      Promise.resolve({
        kind: "confirmed",
        data: {
          candidates: [
            {
              title: "The Tortoise and the Hare",
              authors: [],
              otherPageCounts: [],
            },
          ],
          more: false,
        },
      }),
  }));

  await books.search.find();

  expect(books.search.candidates.value).toEqual([
    {
      title: "The Tortoise and the Hare",
      translator: null,
      publisher: null,
      year: null,
      edition: null,
      author: null,
      language: null,
      coverUrl: null,
      choice: "chooseCandidateTitle",
    },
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
  const { books } = await deviceOfBookworm(
    (server) => (slow.current = slowSearch(server)),
  );
  books.search.changeText("fox");
  expect(books.search.action.value).toBe("findBookAction");

  const finding = books.search.find();
  void books.search.find();

  expect(books.search.searching.value).toBe(true);
  expect(books.search.action.value).toBe("findBookWaiting");
  expect(slow.current?.answers).toHaveLength(1);
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: false },
  });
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
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual([
    "The Tortoise and the Hare",
  ]);
});

test("SCREEN-006 choosing a candidate fills the form and keeps the candidates and the search text", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("fox");
  await books.search.find();

  books.search.choose(0);

  expect([
    books.form.title.value,
    books.form.author.value,
    books.form.pageCount.value,
  ]).toEqual(["The Fox and the Crow", "Aesop", "48"]);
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
  const { server, accountId, books } = await deviceOfBookworm(
    (core) => (slow.current = slowSearch(core)),
  );
  books.search.changeText("fox");
  const finding = books.search.find();

  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: false },
  });
  await finding;

  expect(books.search.candidates.value).toEqual([]);
  expect(books.search.searching.value).toBe(false);
  expect(books.search.text.value).toBe("");
});

test("the account that signed in again may search while an answer of its earlier sign-in is on its way", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { server, accountId, books } = await deviceOfBookworm(
    (core) => (slow.current = slowSearch(core)),
  );
  books.search.changeText("fox");
  const first = books.search.find();
  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;
  books.search.changeText("hare");
  const second = books.search.find();

  slow.current?.answers[1]?.({
    kind: "confirmed",
    data: { candidates: [foxes[1]], more: false },
  });
  await second;
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: false },
  });
  await first;

  expect(books.search.candidates.value).toHaveLength(1);
  expect(books.search.searching.value).toBe(false);
});

test("an answer 'not signed in' ends the sign-in, unless the sign-in changed meanwhile", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { accountId, books, expired } = await deviceOfBookworm(
    (core) => (slow.current = slowSearch(core)),
  );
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
  const some = await deviceOfBookworm(undefined, {
    languages: [dutch, french],
  });

  expect(none.books.search.languageOptions.value).toEqual([english]);
  expect(some.books.search.languageOptions.value).toEqual([dutch, french]);
  expect(some.books.search.language.value).toBeNull();
});

test("SCREEN-016 the device keeps the choice, and a choice that is no option any more is any language", async () => {
  const storage = fakeStorage();
  const first = await deviceOfBookworm(undefined, {
    languages: [dutch, french],
    storage,
  });

  first.books.search.chooseLanguage(french);
  const again = await deviceOfBookworm(undefined, {
    languages: [dutch, french],
    storage,
  });
  const without = await deviceOfBookworm(undefined, {
    languages: [dutch],
    storage,
  });

  expect(again.books.search.language.value).toBe(french);
  expect(without.books.search.language.value).toBeNull();
  again.books.search.chooseLanguage(null);
  expect(
    (await deviceOfBookworm(undefined, { languages: [dutch, french], storage }))
      .books.search.language.value,
  ).toBeNull();
});

test("SCREEN-016 a new choice of language searches again from the first page, and sends nothing before a search", async () => {
  const { server, books } = await deviceOfBookworm(undefined, {
    languages: [english, dutch],
  });
  books.search.chooseLanguage(dutch);
  expect(server.searchRequests).toEqual([]);
  books.search.changeText("tale");
  await books.search.find();
  expect(server.searchRequests).toEqual([
    { text: "tale", language: dutch, page: 1 },
  ]);

  books.search.chooseLanguage(english);
  await settled();

  expect(server.searchRequests.at(-1)).toEqual({
    text: "tale",
    language: english,
    page: 1,
  });
  expect(
    books.search.candidates.value.every(
      (candidate) => candidate.language === english,
    ),
  ).toBe(true);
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

  expect(server.searchRequests.at(-1)).toEqual({
    text: "tale",
    author: "Bram Tale",
    page: 1,
  });
  expect(books.search.authorChips.value).toEqual([
    { name: "Bram Tale", pressed: true },
  ]);

  books.search.chooseAuthor("Bram Tale");
  await settled();

  expect(server.searchRequests.at(-1)).toEqual({ text: "tale", page: 1 });
  expect(books.search.authorChips.value).toHaveLength(2);
});

test("there are at most eight chips", async () => {
  const many = Array.from({ length: 10 }, (_, nth) => ({
    title: `Book ${String(nth)}`,
    authors: [`Author ${String(nth)}`],
    otherPageCounts: [],
  }));
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    searchBooks: async () =>
      Promise.resolve({
        kind: "confirmed",
        data: { candidates: many, more: false },
      }),
  }));
  books.search.changeText("book");

  await books.search.find();

  expect(books.search.authorChips.value).toHaveLength(8);
});

test("a search from the button keeps the language and drops the author", async () => {
  const { server, books } = await deviceOfBookworm(undefined, {
    languages: [english, dutch],
  });
  books.search.chooseLanguage(english);
  books.search.changeText("tale");
  await books.search.find();
  books.search.chooseAuthor("Bram Tale");
  await settled();

  await books.search.find();

  expect(server.searchRequests.at(-1)).toEqual({
    text: "tale",
    language: english,
    page: 1,
  });
  expect(books.search.authorChips.value.every(({ pressed }) => !pressed)).toBe(
    true,
  );
});

test("SCREEN-018 the next page is asked with the same text, language and author, and added to the list", async () => {
  const { server, books } = await deviceOfBookworm(undefined, {
    languages: [english, dutch],
  });
  books.search.chooseLanguage(english);
  books.search.changeText("tale");
  await books.search.find();
  expect(books.search.more.value).toBe(true);
  expect(books.search.candidates.value).toHaveLength(5);

  await books.search.loadMore();

  expect(server.searchRequests.at(-1)).toEqual({
    text: "tale",
    language: english,
    page: 2,
  });
  expect(books.search.candidates.value).toHaveLength(7);
  expect(books.search.more.value).toBe(false);
  await books.search.loadMore();
  expect(server.searchRequests).toHaveLength(2);
});

test("SCREEN-018 two presses while a page loads send one request", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm(
    (core) => (slow.current = slowSearch(core)),
  );
  books.search.changeText("tale");
  const finding = books.search.find();
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: true },
  });
  await finding;

  const one = books.search.loadMore();
  const two = books.search.loadMore();

  expect(slow.current?.answers).toHaveLength(2);
  expect(books.search.loadingMore.value).toBe(true);
  slow.current?.answers[1]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: false },
  });
  await Promise.all([one, two]);
  expect(books.search.candidates.value).toHaveLength(4);
});

test("an answer to the next page that arrives after a new search is ignored", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm(
    (core) => (slow.current = slowSearch(core)),
  );
  books.search.changeText("tale");
  const finding = books.search.find();
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: true },
  });
  await finding;
  const loading = books.search.loadMore();
  books.search.changeText("hare");
  const second = books.search.find();
  slow.current?.answers[2]?.({
    kind: "confirmed",
    data: { candidates: [foxes[1]], more: false },
  });
  await second;

  slow.current?.answers[1]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: true },
  });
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
    searchBooks: async () =>
      Promise.resolve({
        kind: "rejected",
        code: "book_search_author_too_long",
      }),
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
          ? Promise.resolve({
              kind: "confirmed",
              data: { candidates: [], more: false },
            })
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

  expect(sent.at(-1)).toEqual({
    text: "tale",
    language: dutch,
    author: "Bram Tale",
    page: 1,
  });
  expect(books.search.authorChips.value).toEqual([
    { name: "Bram Tale", pressed: true },
  ]);
  books.search.chooseAuthor("Bram Tale");
  await settled();
  expect(sent.at(-1)).toEqual({ text: "tale", language: dutch, page: 1 });
});

test("SCREEN-016 a new choice of language searches the trimmed text of the field, and sends nothing when the field is blank", async () => {
  const { server, books } = await deviceOfBookworm(undefined, {
    languages: [english, dutch],
  });
  books.search.changeText("tale");
  await books.search.find();

  books.search.changeText("  fox ");
  books.search.chooseLanguage(dutch);
  await settled();
  expect(server.searchRequests.at(-1)).toEqual({
    text: "fox",
    language: dutch,
    page: 1,
  });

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
  expect(server.searchRequests.at(-1)).toEqual({
    text: "tale",
    author: "Anna Tale",
    page: 1,
  });
});

test("SCREEN-018 'book not found' does not show while a next page exists, and shows when the last page leaves nothing", async () => {
  let page = 0;
  const { books } = await deviceOfBookworm((core) => ({
    ...core,
    searchBooks: async () => {
      page += 1;
      return Promise.resolve({
        kind: "confirmed",
        data: { candidates: [], more: page < 2 },
      });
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
        ? Promise.resolve({
            kind: "confirmed",
            data: { candidates: [], more: true },
          })
        : Promise.resolve({
            kind: "confirmed",
            data: { candidates: foxes, more: false },
          });
    },
  }));
  books.search.changeText("tale");
  await books.search.find();

  await books.search.loadMore();

  expect(books.search.candidates.value.length).toBeGreaterThan(0);
  expect(books.search.failure.value).toBeNull();
});

const cover = new Blob(["a cover"], { type: "image/jpeg" });

/** A core server that reads every photo and every text as the recognition, and counts the requests. */
function reading(
  recognition: Answer<Recognition>,
): (server: FakeCoreServer) => BookApi {
  return (server) => ({
    ...server,
    recognisePhoto: async () => Promise.resolve(recognition),
    recogniseText: async () => Promise.resolve(recognition),
  });
}

function recognised(data: Recognition): Answer<Recognition> {
  return { kind: "confirmed", data };
}

test("SCREEN-019 a photo is scaled, read, and its title and author search the catalogue at once", async () => {
  const { server, books, photos } = await deviceOfBookworm();

  await books.search.searchPhoto(cover);

  expect(photos.scaled).toEqual([cover]);
  expect(server.recognisedPhotos).toEqual([
    {
      bytes: new Uint8Array([0xff, 0xd8, 0xff, 0xe0]),
      mediaType: "image/jpeg",
    },
  ]);
  expect(server.searchRequests).toEqual([
    {
      text: "A Tale of 2 Owls",
      author: "Anna Tale",
      language: english,
      page: 1,
    },
  ]);
  expect(books.search.text.value).toBe("A Tale of 2 Owls");
  expect(books.search.authorChips.value).toEqual([
    { name: "Anna Tale", pressed: true },
  ]);
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual([
    "A Tale of 2 Owls",
  ]);
  expect(books.search.recognising.value).toBe(false);
  expect(books.search.recognitionFailure.value).toBeNull();
});

test("SCREEN-019 a recognition with an ISBN searches the ISBN and no author", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(
      recognised({
        title: "A Tale of 2 Owls",
        author: "Anna Tale",
        isbn: "9780306406157",
      }),
    ),
  );

  await books.search.searchPhoto(cover);

  expect(server.searchRequests[0]).toEqual({
    text: "9780306406157",
    page: 1,
  });
});

test("SCREEN-019 an ISBN names one edition, so its search sends no language", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(recognised({ isbn: "9780306406157", language: english })),
    { languages: [english, dutch] },
  );
  books.search.chooseLanguage(dutch);

  await books.search.searchPhoto(cover);

  expect(server.searchRequests.at(-1)).toEqual({
    text: "9780306406157",
    page: 1,
  });
});

test("SCREEN-019 an ISBN that finds nothing is followed once by the title with the author", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(
      recognised({
        title: "A Tale of 2 Owls",
        author: "Anna Tale",
        isbn: "9780306406157",
      }),
    ),
    { languages: [english] },
  );

  await books.search.searchPhoto(cover);

  expect(server.searchRequests).toEqual([
    { text: "9780306406157", page: 1 },
    { text: "A Tale of 2 Owls", author: "Anna Tale", page: 1 },
  ]);
  expect(books.search.text.value).toBe("A Tale of 2 Owls");
  expect(books.search.authorChips.value).toEqual([
    { name: "Anna Tale", pressed: true },
  ]);
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual([
    "A Tale of 2 Owls",
  ]);
});

test("SCREEN-019 an ISBN that finds nothing sends no second search without a title, or with the same query", async () => {
  const bare = await deviceOfBookworm(
    reading(recognised({ isbn: "9780306406157" })),
  );
  await bare.books.search.searchPhoto(cover);
  expect(bare.server.searchRequests).toEqual([
    { text: "9780306406157", page: 1 },
  ]);

  const same = await deviceOfBookworm(
    reading(recognised({ title: "9780306406157", isbn: "9780306406157" })),
  );
  await same.books.search.searchPhoto(cover);
  expect(same.server.searchRequests).toEqual([
    { text: "9780306406157", page: 1 },
  ]);
});

test("SCREEN-019 a photo that fails does not leave a search in flight stuck", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm((server) => {
    slow.current = {
      ...slowSearch(server),
      recognisePhoto: async () =>
        Promise.resolve({
          kind: "rejected",
          code: "book_recognition_unavailable",
        }),
    };
    return slow.current;
  });
  books.search.changeText("fox");
  const finding = books.search.find();
  await settled();

  await books.search.searchPhoto(cover);
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: false },
  });
  await finding;

  expect(books.search.searching.value).toBe(false);
  void books.search.find();
  await settled();
  expect(slow.current?.answers.length).toBe(2);
});

test("SCREEN-019 a photo that fails does not leave a next page in flight stuck", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm((server) => {
    slow.current = {
      ...slowSearch(server),
      recognisePhoto: async () =>
        Promise.resolve({
          kind: "rejected",
          code: "book_recognition_unavailable",
        }),
    };
    return slow.current;
  });
  books.search.changeText("fox");
  const finding = books.search.find();
  await settled();
  slow.current?.answers[0]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: true },
  });
  await finding;
  const loading = books.search.loadMore();
  await settled();

  await books.search.searchPhoto(cover);
  slow.current?.answers[1]?.({
    kind: "confirmed",
    data: { candidates: foxes, more: true },
  });
  await loading;

  expect(books.search.loadingMore.value).toBe(false);
});

test("SCREEN-019 a recognition without an author searches the title alone", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(recognised({ title: "fox" })),
  );

  await books.search.searchPhoto(cover);

  expect(server.searchRequests).toEqual([{ text: "fox", page: 1 }]);
});

test("SCREEN-019 the language of a recognition switches the picker when the account reads it, and stays out when not", async () => {
  const read = (language: LanguageCode) =>
    reading(recognised({ title: "fox", language }));
  const reads = await deviceOfBookworm(read(dutch), {
    languages: [english, dutch],
  });

  await reads.books.search.searchPhoto(cover);

  expect(reads.books.search.language.value).toBe(dutch);
  expect(reads.server.searchRequests).toEqual([
    { text: "fox", language: dutch, page: 1 },
  ]);

  const stays = await deviceOfBookworm(read(knownLanguage("de")), {
    languages: [english, dutch],
  });
  stays.books.search.chooseLanguage(english);

  await stays.books.search.searchPhoto(cover);

  expect(stays.books.search.language.value).toBe(english);
  expect(stays.server.searchRequests).toEqual([
    { text: "fox", language: english, page: 1 },
  ]);
});

test("SCREEN-019 the language of a recognition is no choice of the reader, so the device keeps nothing", async () => {
  const storage = fakeStorage();
  const { books } = await deviceOfBookworm(
    reading(recognised({ title: "fox", language: dutch })),
    {
      languages: [english, dutch],
      storage,
    },
  );

  await books.search.searchPhoto(cover);

  expect(storage.getItem("dogear.searchLanguage")).toBeNull();
});

test("SCREEN-019 a photo that the device cannot read as an image is told and sends nothing", async () => {
  const { server, books } = await deviceOfBookworm();

  await books.search.searchPhoto(new Blob(["text"], { type: "text/plain" }));

  expect(books.search.recognitionFailure.value).toBe(
    "rejectionBookPhotoMalformed",
  );
  expect(server.recognisedPhotos).toEqual([]);
  expect(books.search.recognising.value).toBe(false);
});

test.each([
  ["book_not_recognised", "rejectionBookNotRecognised"],
  ["book_recognition_unavailable", "rejectionBookRecognitionUnavailable"],
  ["book_photo_too_large", "rejectionBookPhotoTooLarge"],
  ["book_photo_malformed", "rejectionBookPhotoMalformed"],
] as const)(
  "SCREEN-019 a photo that is refused with %s is told and keeps the field",
  async (code, message) => {
    const { server, books } = await deviceOfBookworm(
      reading({ kind: "rejected", code }),
    );
    books.search.changeText("my own words");

    await books.search.searchPhoto(cover);

    expect(books.search.recognitionFailure.value).toBe(message);
    expect(books.search.text.value).toBe("my own words");
    expect(server.searchRequests).toEqual([]);
    expect(books.search.recognising.value).toBe(false);
  },
);

test("a photo that the core server does not answer is told and is sent once", async () => {
  let sent = 0;
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    recognisePhoto: async () => {
      sent += 1;
      return Promise.resolve({ kind: "unreachable" });
    },
  }));

  await books.search.searchPhoto(cover);

  expect(books.search.recognitionFailure.value).toBe("tryAgainLater");
  expect(sent).toBe(1);
});

test("an answer 'not signed in' to a photo ends the sign-in", async () => {
  const { books, expired } = await deviceOfBookworm(
    reading({ kind: "notSignedIn" }),
  );

  await books.search.searchPhoto(cover);

  expect(expired()).toBe(1);
});

test("nothing of a photo is sent before the core server has confirmed the sign-in", async () => {
  const { server, books } = device();

  await books.search.searchPhoto(cover);

  expect(books.search.recognitionFailure.value).toBe("tryAgainLater");
  expect(server.recognisedPhotos).toEqual([]);
});

test("a recognition says so while it waits, and the messages of an earlier search are gone", async () => {
  const answers: ((answer: Answer<Recognition>) => void)[] = [];
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    recognisePhoto: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  }));
  books.search.changeText("nothing");
  await books.search.find();
  expect(books.search.failure.value).toBe("bookNotFound");

  const reads = books.search.searchPhoto(cover);
  await settled();

  expect(books.search.recognising.value).toBe(true);
  expect(books.search.failure.value).toBeNull();
  answers[0]?.(recognised({ title: "fox" }));
  await reads;
  expect(books.search.recognising.value).toBe(false);
});

test("a recognition that a newer search overtook is ignored", async () => {
  const answers: ((answer: Answer<Recognition>) => void)[] = [];
  const { server, books } = await deviceOfBookworm((core) => ({
    ...core,
    recognisePhoto: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  }));
  const reads = books.search.searchPhoto(cover);
  await settled();
  books.search.changeText("tortoise");
  await books.search.find();

  answers[0]?.(recognised({ title: "fox" }));
  await reads;

  expect(server.searchRequests).toEqual([{ text: "tortoise", page: 1 }]);
  expect(books.search.text.value).toBe("tortoise");
  expect(books.search.recognising.value).toBe(false);
});

test("a photo that a newer photo overtook is ignored", async () => {
  const answers: ((answer: Answer<Recognition>) => void)[] = [];
  const { server, books } = await deviceOfBookworm((core) => ({
    ...core,
    recognisePhoto: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  }));
  const first = books.search.searchPhoto(cover);
  await settled();
  const second = books.search.searchPhoto(cover);
  await settled();

  answers[1]?.(recognised({ title: "tortoise" }));
  await second;
  answers[0]?.(recognised({ title: "fox" }));
  await first;

  expect(server.searchRequests).toEqual([{ text: "tortoise", page: 1 }]);
});

test("a recognition without a title and an ISBN searches nothing and says that no book was recognised", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(recognised({ author: "Aesop" })),
  );

  await books.search.searchPhoto(cover);

  expect(books.search.recognitionFailure.value).toBe(
    "rejectionBookNotRecognised",
  );
  expect(server.searchRequests).toEqual([]);
});

test("SCREEN-020 a search that finds nothing asks for the title and the author in the text, and searches again with them", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("A Tale of 2 Owls by Anna Tale");

  await books.search.find();

  expect(server.recognisedTexts).toEqual(["A Tale of 2 Owls by Anna Tale"]);
  expect(server.searchRequests).toEqual([
    { text: "A Tale of 2 Owls by Anna Tale", page: 1 },
    { text: "A Tale of 2 Owls", author: "Anna Tale", page: 1 },
  ]);
  expect(books.search.text.value).toBe("A Tale of 2 Owls");
  expect(books.search.authorChips.value).toEqual([
    { name: "Anna Tale", pressed: true },
  ]);
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual([
    "A Tale of 2 Owls",
  ]);
  expect(books.search.failure.value).toBeNull();
  expect(books.search.recognising.value).toBe(false);
});

test("SCREEN-020 a split with an ISBN searches the ISBN, and the language of a split changes nothing", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(
      recognised({
        title: "something else",
        author: "Aesop",
        isbn: "9780306406157",
        language: dutch,
      }),
    ),
    { languages: [english, dutch] },
  );
  books.search.changeText("nothing at all");

  await books.search.find();

  // The ISBN, then the title with the author, then the title without the author.
  expect(server.searchRequests.at(-3)).toEqual({
    text: "9780306406157",
    page: 1,
  });
  expect(books.search.language.value).toBeNull();
});

test("SCREEN-020 the split is asked once: the search that follows it asks no split", async () => {
  const asked: string[] = [];
  const counting = await deviceOfBookworm((core) => ({
    ...core,
    recogniseText: async (text) => {
      asked.push(text);
      return Promise.resolve(
        recognised({ title: "still nothing", author: "Nobody" }),
      );
    },
  }));
  counting.books.search.changeText("nothing at all");

  await counting.books.search.find();

  expect(asked).toEqual(["nothing at all"]);
  expect(counting.server.searchRequests).toEqual([
    { text: "nothing at all", page: 1 },
    { text: "still nothing", author: "Nobody", page: 1 },
    { text: "still nothing", page: 1 },
  ]);
  expect(counting.books.search.failure.value).toBe("bookNotFound");
});

test("SCREEN-020 a split that gives the same text and no author sends no second search, and the plain message stays", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("  A Book Nobody Wrote ");

  await books.search.find();

  expect(server.recognisedTexts).toEqual(["  A Book Nobody Wrote "]);
  expect(server.searchRequests).toHaveLength(1);
  expect(books.search.failure.value).toBe("bookNotFound");
  expect(books.search.recognitionFailure.value).toBeNull();

  const loud = await deviceOfBookworm(
    reading(recognised({ title: "A BOOK nobody wrote" })),
  );
  loud.books.search.changeText("a book nobody wrote");

  await loud.books.search.find();

  expect(loud.server.searchRequests).toHaveLength(1);
  expect(loud.books.search.failure.value).toBe("bookNotFound");
});

test.each([
  ["a refusal", { kind: "rejected", code: "book_not_recognised" }],
  [
    "an outage of the LLM",
    { kind: "rejected", code: "book_recognition_unavailable" },
  ],
  ["no answer", { kind: "unreachable" }],
] as const)(
  "SCREEN-020 a split that fails with %s adds no message to the plain one",
  async (_name, answer) => {
    const { server, books } = await deviceOfBookworm(reading(answer));
    books.search.changeText("nothing at all");

    await books.search.find();

    expect(server.searchRequests).toHaveLength(1);
    expect(books.search.failure.value).toBe("bookNotFound");
    expect(books.search.recognitionFailure.value).toBeNull();
    expect(books.search.recognising.value).toBe(false);
  },
);

test("SCREEN-020 an answer 'not signed in' to a split ends the sign-in", async () => {
  const { books, expired } = await deviceOfBookworm(
    reading({ kind: "notSignedIn" }),
  );
  books.search.changeText("nothing at all");

  await books.search.find();

  expect(expired()).toBe(1);
});

test("SCREEN-020 a search that finds a book asks no split", async () => {
  const { server, books } = await deviceOfBookworm();
  books.search.changeText("fox");

  await books.search.find();

  expect(server.recognisedTexts).toEqual([]);
});

test("SCREEN-020 a search that finds nothing on its first page but has a next page asks no split", async () => {
  const { server, books } = await deviceOfBookworm((core) => ({
    ...core,
    searchBooks: async () =>
      Promise.resolve({
        kind: "confirmed",
        data: { candidates: [], more: true },
      }),
  }));
  books.search.changeText("nothing at all");

  await books.search.find();

  expect(server.recognisedTexts).toEqual([]);
});

test("SCREEN-020 a chip and a change of language that find nothing ask no split", async () => {
  let asked = 0;
  const { server, books } = await deviceOfBookworm(
    (core) => ({
      ...core,
      searchBooks: async (request) => {
        asked += 1;
        return core.searchBooks(
          asked === 1 ? request : { ...request, text: "nothing at all" },
        );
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

  expect(asked).toBe(3);
  expect(books.search.candidates.value).toEqual([]);
  expect(server.recognisedTexts).toEqual([]);
});

test("SCREEN-020 the next page that finds nothing asks no split", async () => {
  let page = 0;
  const { server, books } = await deviceOfBookworm((core) => ({
    ...core,
    searchBooks: async () => {
      page += 1;
      return Promise.resolve({
        kind: "confirmed",
        data: { candidates: [], more: page === 1 },
      });
    },
  }));
  books.search.changeText("nothing at all");
  await books.search.find();

  await books.search.loadMore();

  expect(books.search.failure.value).toBe("bookNotFound");
  expect(server.recognisedTexts).toEqual([]);
});

test("SCREEN-020 a split that a newer search overtook is ignored", async () => {
  const answers: ((answer: Answer<Recognition>) => void)[] = [];
  const { server, books } = await deviceOfBookworm((core) => ({
    ...core,
    recogniseText: async () =>
      new Promise((resolve) => {
        answers.push(resolve);
      }),
  }));
  books.search.changeText("nothing at all");
  const finding = books.search.find();
  await settled();
  expect(books.search.recognising.value).toBe(true);
  books.search.changeText("fox");
  await books.search.find();

  answers[0]?.(recognised({ title: "tortoise" }));
  await finding;

  expect(server.searchRequests.map(({ text }) => text)).toEqual([
    "nothing at all",
    "fox",
  ]);
  expect(books.search.text.value).toBe("fox");
  expect(books.search.recognising.value).toBe(false);
});

test("SCREEN-021 a photo that finds no book keeps what was read, and typing the book fills the form with it", async () => {
  const { books } = await deviceOfBookworm(
    reading(recognised({ title: "Nobody Wrote This", author: "Zed Nobody", isbn: "9780306406157", language: english })),
    { languages: [english, dutch] },
  );
  await books.search.searchPhoto(cover);
  expect(books.search.unfound.value).toEqual({
    title: "Nobody Wrote This",
    author: "Zed Nobody",
    isbn: "9780306406157",
    language: english,
  });

  books.search.typeUnfound();

  expect(books.form.title.value).toBe("Nobody Wrote This");
  expect(books.form.author.value).toBe("Zed Nobody");
  expect(books.form.language.value).toBe(english);
});

test("SCREEN-021 a search that finds a book, and a typed search that is not split, offer no typed form", async () => {
  const found = await deviceOfBookworm();
  await found.books.search.searchPhoto(cover);
  expect(found.books.search.unfound.value).toBeNull();

  const typed = await deviceOfBookworm();
  typed.books.search.changeText("a book that nobody wrote");
  await typed.books.search.find();
  expect(typed.books.search.failure.value).toBe("bookNotFound");
  expect(typed.books.search.unfound.value).toBeNull();
});

test("SCREEN-021 a typed search that is split and finds nothing offers the typed form with the split", async () => {
  const { books } = await deviceOfBookworm();
  books.search.changeText("Nobody Wrote This by Zed Nobody");

  await books.search.find();

  expect(books.search.unfound.value).toEqual({ title: "Nobody Wrote This", author: "Zed Nobody" });
  books.search.typeUnfound();
  expect(books.form.title.value).toBe("Nobody Wrote This");
});

test("SCREEN-019 a recognition with a translator searches the title followed by the translator, with the author as the filter", async () => {
  const requests: string[] = [];
  const { books } = await deviceOfBookworm((server) => ({
    ...server,
    recognisePhoto: async () =>
      Promise.resolve(recognised({ title: "Ilias", author: "Homerus", translator: "Lateur" })),
    searchBooks: async (search) => {
      requests.push(`${search.text}|${search.author ?? ""}`);
      return Promise.resolve({ kind: "confirmed", data: { candidates: [foxes[0]], more: false } });
    },
  }));

  await books.search.searchPhoto(cover);

  expect(requests).toEqual(["Ilias Lateur|Homerus"]);
  expect(books.search.text.value).toBe("Ilias Lateur");
});

test("SCREEN-019 a search with the translator that finds nothing is followed by the title with the author alone", async () => {
  const { server, books } = await deviceOfBookworm(
    reading(recognised({ title: "A Tale of 2 Owls", author: "Anna Tale", translator: "Zed" })),
    { languages: [english] },
  );

  await books.search.searchPhoto(cover);

  expect(server.searchRequests.map(({ text, author }) => [text, author])).toEqual([
    ["A Tale of 2 Owls Zed", "Anna Tale"],
    ["A Tale of 2 Owls", "Anna Tale"],
  ]);
  expect(books.search.text.value).toBe("A Tale of 2 Owls");
  expect(books.search.candidates.value).toHaveLength(1);
});

const DAY = 24 * 60 * 60 * 1000;

/** A new device on the storage and the clock of an earlier one, signed in as the account. */
async function reopened(
  earlier: Device,
  account: Account = bookworm,
  api?: (server: FakeCoreServer) => BookApi,
  languages: readonly LanguageCode[] = [english],
): Promise<Device> {
  const made = device(api, { storage: earlier.storage, clock: earlier.clock, languages });
  made.server.holdSignIn(account);
  made.accountId.value = account.id;
  await settled();
  return made;
}

async function searched(text: string): Promise<Device> {
  const first = await deviceOfBookworm(undefined, { languages: [english] });
  first.books.search.changeText(text);
  await first.books.search.find();
  return first;
}

test("SCREEN-023 a device that reopens for the account that searched shows its text, candidates, author chips and more, and sends no request", async () => {
  const first = await searched("tale");
  const before = first.books.search.candidates.value;

  const second = await reopened(first);

  expect(second.books.search.text.value).toBe("tale");
  expect(second.books.search.candidates.value).toEqual(before);
  expect(second.books.search.authorChips.value.length).toBeGreaterThan(0);
  expect(second.books.search.more.value).toBe(true);
  expect(second.server.searchRequests).toEqual([]);
  await second.books.search.loadMore();
  expect(second.server.searchRequests.map(({ page }) => page)).toEqual([2]);
  expect(second.books.search.candidates.value.length).toBeGreaterThan(before.length);
});

test("SCREEN-023 another account gets no search of the account that searched", async () => {
  const first = await searched("tale");

  const second = await reopened(first, storyteller);

  expect(second.books.search.text.value).toBe("");
  expect(second.books.search.candidates.value).toEqual([]);
});

test("SCREEN-023 a search of more than 24 hours ago is not shown", async () => {
  const first = await searched("tale");
  first.clock.advance(DAY + 1);

  const second = await reopened(first);

  expect(second.books.search.text.value).toBe("");
  expect(second.books.search.candidates.value).toEqual([]);
});

test("SCREEN-023 a search of less than 24 hours ago is shown", async () => {
  const first = await searched("tale");
  first.clock.advance(DAY - 1);

  const second = await reopened(first);

  expect(second.books.search.text.value).toBe("tale");
});

test("SCREEN-023 an added book, a sign-out and a change of account remove the stored search", async () => {
  const added = await searched("hare");
  added.books.search.choose(0);
  await added.books.form.submit();
  expect((await reopened(added)).books.search.candidates.value).toEqual([]);

  const out = await searched("tale");
  out.accountId.value = null;
  out.signedOut.value = true;
  expect((await reopened(out)).books.search.candidates.value).toEqual([]);

  const other = await searched("tale");
  other.server.holdSignIn(storyteller);
  other.accountId.value = storyteller.id;
  expect((await reopened(other)).books.search.candidates.value).toEqual([]);
});

test("SCREEN-023 a search that is stored in a form that is not readable is ignored without a failure, and removed", async () => {
  for (const kept of ["{not json", JSON.stringify({ text: 3 }), JSON.stringify({ account: bookworm.id })]) {
    const storage = fakeStorage();
    storage.setItem(SEARCH_KEY, kept);

    const made = await deviceOfBookworm(undefined, { storage });

    expect(made.books.search.text.value).toBe("");
    expect(made.books.search.candidates.value).toEqual([]);
    expect(storage.getItem(SEARCH_KEY)).toBeNull();
    // The copy that the reading of an unreadable value keeps would hold the titles of the books.
    expect(storage.getItem(`${SEARCH_KEY}.unreadable`)).toBeNull();
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "bookSearch" }]);
  }
});

const isbnHit: Candidate ={ title: "Ilias", authors: [], otherPageCounts: [], coverId: "77" };

/** A catalogue that answers the ISBN with `isbnHit`, and any other text with `text` by page. */
function isbnAndText(
  pages: readonly (readonly Candidate[])[],
  isbn: readonly Candidate[] = [isbnHit],
): { readonly api: (server: FakeCoreServer) => BookApi; readonly asked: string[] } {
  const asked: string[] = [];
  return {
    asked,
    api: (server) => ({
      ...server,
      recognisePhoto: async () =>
        Promise.resolve(recognised({ title: "Ilias", translator: "Lateur", isbn: "9789025305161" })),
      searchBooks: async (search) => {
        asked.push(`${search.text}#${String(search.page)}`);
        const candidates = search.text === "9789025305161" ? isbn : (pages[search.page - 1] ?? []);
        return Promise.resolve({
          kind: "confirmed",
          data: { candidates, more: search.text !== "9789025305161" && search.page < pages.length },
        });
      },
    }),
  };
}

test("SCREEN-022 the candidates of the ISBN come first, those of the title after them without a copy of one, and more books continues the title search", async () => {
  const catalogue = isbnAndText([[isbnHit, foxes[0]], [foxes[1]]]);
  const { books } = await deviceOfBookworm(catalogue.api);

  await books.search.searchPhoto(cover);

  expect(catalogue.asked).toEqual(["9789025305161#1", "Ilias Lateur#1"]);
  expect(books.search.candidates.value.map(({ title, author }) => [title, author])).toEqual([
    ["Ilias", null],
    ["The Fox and the Crow", "Aesop"],
  ]);
  expect(books.search.more.value).toBe(true);
  await books.search.loadMore();
  expect(catalogue.asked.at(-1)).toBe("Ilias Lateur#2");
  expect(books.search.candidates.value).toHaveLength(3);
});

test("SCREEN-022 an ISBN that finds a book keeps it when the title search finds nothing, and tells nothing is missing", async () => {
  const catalogue = isbnAndText([]);
  const { books } = await deviceOfBookworm(catalogue.api);

  await books.search.searchPhoto(cover);

  expect(books.search.candidates.value.map(({ title }) => title)).toEqual(["Ilias"]);
  expect(books.search.failure.value).toBeNull();
  expect(books.search.unfound.value).toBeNull();
});

test("SCREEN-022 an ISBN that finds nothing leaves the candidates of the title search alone", async () => {
  const catalogue = isbnAndText([[foxes[0]]], []);
  const { books } = await deviceOfBookworm(catalogue.api);

  await books.search.searchPhoto(cover);

  expect(books.search.candidates.value.map(({ title }) => title)).toEqual(["The Fox and the Crow"]);
});

/** A catalogue that logs "text|author|language" of each request and answers by the log line. */
function logging(
  answers: Readonly<Record<string, readonly Candidate[]>>,
  log: string[],
  recognition: Recognition,
  more = false,
): (server: FakeCoreServer) => BookApi {
  return (server) => ({
    ...server,
    recognisePhoto: async () => Promise.resolve(recognised(recognition)),
    searchBooks: async (search) => {
      const line = `${search.text}|${search.author ?? ""}|${search.language ?? ""}`;
      log.push(line);
      const candidates = search.page === 1 ? (answers[line] ?? []) : [];
      return Promise.resolve({
        kind: "confirmed",
        data: { candidates, more: more && candidates.length > 0 },
      });
    },
  });
}

const ISBN = "9789025305161";
const ILIAS: Recognition = { title: "Ilias", author: "Homerus", translator: "Lateur", isbn: ISBN };

test("SCREEN-022 an ISBN that finds a book is followed by the title with the author when the title with the translator finds nothing", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(
    logging({ [`${ISBN}||`]: [isbnHit], "Ilias|Homerus|": [foxes[0]] }, log, ILIAS),
  );

  await books.search.searchPhoto(cover);

  expect(log).toEqual([`${ISBN}||`, "Ilias Lateur|Homerus|", "Ilias|Homerus|"]);
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual(["Ilias", "The Fox and the Crow"]);
  expect(books.search.text.value).toBe(ISBN);
  expect(books.search.failure.value).toBeNull();
});

test("SCREEN-016 a new choice of language after an ISBN-first search repeats the ISBN and the text with the author", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(
    logging({ [`${ISBN}||`]: [isbnHit], "Ilias Lateur|Homerus|": [foxes[0]], "Ilias Lateur|Homerus|nl": [foxes[1]] }, log, ILIAS),
    { languages: [english, dutch] },
  );
  await books.search.searchPhoto(cover);

  books.search.chooseLanguage(dutch);
  await settled();

  expect(log.slice(2)).toEqual([`${ISBN}||`, "Ilias Lateur|Homerus|nl"]);
  expect(books.search.candidates.value.map(({ author }) => author)).toEqual([null, "Jean de La Fontaine"]);
  expect(books.search.text.value).toBe(ISBN);
});

test("SCREEN-022 a search that a tap on a language overtook leaves the field and the unfound recognition alone", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { books } = await deviceOfBookworm(
    (core) => {
      const api = slowSearch(core);
      slow.current = api;
      return { ...api, recognisePhoto: async () => Promise.resolve(recognised({ title: "Ilias", isbn: ISBN })) };
    },
    { languages: [english, dutch] },
  );
  const photo = books.search.searchPhoto(cover);
  await settled();

  books.search.chooseLanguage(dutch);
  slow.current?.answers[1]?.({ kind: "confirmed", data: { candidates: foxes, more: false } });
  await settled();
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: [], more: false } });
  await photo;

  expect(books.search.text.value).toBe(ISBN);
  expect(books.search.unfound.value).toBeNull();
  expect(books.search.candidates.value).toHaveLength(2);
});

test("SCREEN-023 a search of an account whose request ends after the account changed leaves no text of it, in the field or on the device", async () => {
  const slow = { current: null as ReturnType<typeof slowSearch> | null };
  const { server, accountId, books, storage } = await deviceOfBookworm((core) => {
    const api = slowSearch(core);
    slow.current = api;
    return { ...api, recognisePhoto: async () => Promise.resolve(recognised({ title: "Ilias", isbn: ISBN })) };
  });
  const photo = books.search.searchPhoto(cover);
  await settled();

  accountId.value = null;
  server.holdSignIn(storyteller);
  accountId.value = storyteller.id;
  slow.current?.answers[0]?.({ kind: "confirmed", data: { candidates: [], more: false } });
  await photo;

  expect(books.search.text.value).toBe("");
  expect(books.search.unfound.value).toBeNull();
  expect(storage.getItem(SEARCH_KEY)).toBeNull();
});

test("SCREEN-023 a sign-in that is asked about again is no sign-out, so the kept search stays", async () => {
  const first = await searched("tale");

  first.accountId.value = null;
  first.accountId.value = bookworm.id;

  expect((await reopened(first)).books.search.text.value).toBe("tale");
});

test("SCREEN-022 after a reopening, more books leaves out a book that the ISBN gave", async () => {
  const log: string[] = [];
  const paged = (server: FakeCoreServer): BookApi => ({
    ...logging({}, log, ILIAS)(server),
    searchBooks: async (search) => {
      const page = search.page;
      const isbn = search.text === ISBN;
      const candidates = isbn ? [isbnHit] : page === 1 ? [foxes[0]] : [isbnHit, foxes[1]];
      return Promise.resolve({ kind: "confirmed", data: { candidates, more: !isbn && page === 1 } });
    },
  });
  const first = await deviceOfBookworm(paged);
  await first.books.search.searchPhoto(cover);

  const second = await reopened(first, bookworm, paged);
  await second.books.search.loadMore();

  expect(second.books.search.candidates.value.map(({ title }) => title)).toEqual([
    "Ilias",
    "The Fox and the Crow",
    "The Fox and the Crow",
  ]);
});

test("SCREEN-016 a restored search shows the language that it asked, and the device keeps no choice because of it", async () => {
  const first = await deviceOfBookworm(
    reading(recognised({ title: "A Tale of 9 Owls", language: dutch })),
    { languages: [english, dutch] },
  );
  await first.books.search.searchPhoto(cover);
  expect(first.storage.getItem(SEARCH_LANGUAGE_KEY)).toBeNull();

  const second = await reopened(first, bookworm, undefined, [english, dutch]);

  expect(second.books.search.language.value).toBe(dutch);
  expect(second.storage.getItem(SEARCH_LANGUAGE_KEY)).toBeNull();
});

const TITLE_ONLY: Recognition = { title: "Ilias", author: "Homerus" };
const WITH_TRANSLATOR: Recognition = { title: "Ilias", author: "Homerus", translator: "Lateur" };

test("SCREEN-019 the author filters the title with the translator, and a hit there is the only request", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(logging({ "Ilias Lateur|Homerus|": [foxes[0]] }, log, WITH_TRANSLATOR));

  await books.search.searchPhoto(cover);

  expect(log).toEqual(["Ilias Lateur|Homerus|"]);
  expect(books.search.authorChips.value).toEqual([{ name: "Homerus", pressed: true }]);
});

test("SCREEN-019 a title with the translator that finds nothing is followed by the title with the author", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(logging({ "Ilias|Homerus|": [foxes[0]] }, log, WITH_TRANSLATOR));

  await books.search.searchPhoto(cover);

  expect(log).toEqual(["Ilias Lateur|Homerus|", "Ilias|Homerus|"]);
  expect(books.search.text.value).toBe("Ilias");
});

test("SCREEN-019 when both searches with the author find nothing, the title with the translator is searched without the author, and nothing says that the author was used", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(
    logging({ "Ilias Lateur||": [foxes[0]], "Ilias Lateur||nl": [foxes[1]] }, log, WITH_TRANSLATOR, true),
    { languages: [english, dutch] },
  );

  await books.search.searchPhoto(cover);

  expect(log).toEqual(["Ilias Lateur|Homerus|", "Ilias|Homerus|", "Ilias Lateur||"]);
  expect(books.search.text.value).toBe("Ilias Lateur");
  expect(books.search.authorChips.value.every(({ pressed }) => !pressed)).toBe(true);
  expect(books.search.candidates.value).toHaveLength(1);
  await books.search.loadMore();
  expect(log.at(-1)).toBe("Ilias Lateur||");

  books.search.chooseLanguage(dutch);
  await settled();
  expect(log.slice(4)).toEqual(["Ilias Lateur|Homerus|nl", "Ilias|Homerus|nl", "Ilias Lateur||nl"]);
});

test("SCREEN-019 a recognition without an author has no search without it", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(logging({}, log, { title: "Ilias", translator: "Lateur" }));

  await books.search.searchPhoto(cover);

  expect(log).toEqual(["Ilias Lateur||", "Ilias||"]);
});

test("SCREEN-019 a title that nothing finds, with or without the author, keeps what was read", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(logging({}, log, TITLE_ONLY));

  await books.search.searchPhoto(cover);

  expect(log).toEqual(["Ilias|Homerus|", "Ilias||"]);
  expect(books.search.unfound.value).toEqual(TITLE_ONLY);
  expect(books.search.failure.value).toBe("bookNotFound");
});

test("SCREEN-022 an ISBN that finds a book keeps it when every search of the title finds nothing", async () => {
  const log: string[] = [];
  const { books } = await deviceOfBookworm(logging({ [`${ISBN}||`]: [isbnHit] }, log, ILIAS));

  await books.search.searchPhoto(cover);

  expect(log).toEqual([`${ISBN}||`, "Ilias Lateur|Homerus|", "Ilias|Homerus|", "Ilias Lateur||"]);
  expect(books.search.candidates.value.map(({ title }) => title)).toEqual(["Ilias"]);
  expect(books.search.failure.value).toBeNull();
  expect(books.search.unfound.value).toBeNull();
});
