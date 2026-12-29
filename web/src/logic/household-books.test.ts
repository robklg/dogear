// The paths of the books of a reader and of one book of a reader: what a reload keeps and where a missing choice
// leads (SCREEN-104), and what the reads of a reader's reading need of the sign-in (SCREEN-103).
import { expect, test } from "vitest";

import {
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels,
  fakeCovers,
  fakeCoverStore,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  settled,
  type FakeCoreServer,
} from "../test/fakes";
import { child, read, sibling, storyteller } from "../test/reader";
import { createLogic, type Account } from ".";
import { knownLanguage } from "../mock/language";

const unknown = "00000000-0000-4000-8000-0000000000ff";
const bookPaths = ["/household/reader/books", "/household/reader/book"] as const;

interface Choices {
  readonly readerId?: string;
  readonly book?: { readonly readerId: string; readonly bookId: string };
}

function storageWith({ readerId, book }: Choices): ReturnType<typeof fakeStorage> {
  const storage = fakeStorage();
  if (readerId !== undefined) {
    storage.setItem(`dogear.chosenReader.${storyteller.id}`, JSON.stringify({ readerId }));
  }
  if (book !== undefined) {
    storage.setItem(`dogear.chosenReaderBook.${storyteller.id}`, JSON.stringify(book));
  }
  return storage;
}

async function household(): Promise<{ readonly server: FakeCoreServer; readonly bookId: string }> {
  const server = fakeCoreServer([storyteller, child, sibling]);
  const bookId = await read(server, child, { day: "2026-03-13" });
  return { server, bookId };
}

function open(server: FakeCoreServer, path: string, choices: Choices, storage = storageWith(choices)) {
  const history = fakeHistory(path);
  const scheduler = fakeScheduler();
  const logic = createLogic({
    api: server,
    covers: fakeCovers,
    photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage,
    history,
    clock: fakeClock(),
    scheduler,
    newId: fakeUuidSource(),
    bookLanguage: knownLanguage("en"),
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  const seen: string[] = [];
  logic.view.screen.subscribe((screen) => seen.push(screen));
  const signIn = async (account: Account = storyteller): Promise<void> => {
    await logic.signIn.signIn({ name: account.name, password: PASSWORD });
    await settled();
    await history.moved();
    await settled();
  };
  const paths = (): string[] => history.entries().slice(0, history.current() + 1).map((entry) => entry.path);
  return { logic, history, scheduler, seen, signIn, paths, storage };
}

test("SCREEN-104 a reload on the path of a book keeps it", async () => {
  const { server, bookId } = await household();
  const app = open(server, "/household/reader/book", { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn();

  expect(app.logic.view.screen.value).toBe("readerBook");
  expect(app.logic.readerBooks.book.value?.title).toBe("The Fox and the Crow");
  expect(app.logic.readerBookSessions.shown.value?.kind).toBe("days");
});

test.each(["awaited", "out of reach"])("SCREEN-104 the path of a book stays while its list is %s", async (state) => {
  const { server, bookId } = await household();
  const listing: FakeCoreServer = {
    ...server,
    listBooksOfReader: async () =>
      state === "awaited" ? new Promise(() => undefined) : Promise.resolve({ kind: "unreachable" }),
  };
  const app = open(listing, "/household/reader/book", { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn();

  expect(app.logic.view.screen.value).toBe("readerBook");
  expect(app.logic.readerBooks.notice.value).toBe(
    state === "awaited" ? "readerReadingAwaited" : "readerReadingOffline",
  );
  // One outage is told once on the screen.
  expect(app.logic.readerBookSessions.notice.value).toBeNull();
});

test.each(bookPaths)("SCREEN-104 with no answer yet and in an outage, %s says so once and asks again", async (path) => {
  const { server, bookId } = await household();
  let asked = 0;
  let release: () => void = () => undefined;
  const answered = new Promise<void>((resolve) => {
    release = resolve;
  });
  const failing: FakeCoreServer = {
    ...server,
    listBooksOfReader: async () => {
      asked += 1;
      await answered;
      return { kind: "unreachable" };
    },
    listReadingSessionsOfReader: async () => {
      await answered;
      return { kind: "unreachable" };
    },
  };
  const app = open(failing, path, { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn();
  const notices = (): (string | null)[] =>
    [app.logic.readerBooks.notice.value, app.logic.readerBookSessions.notice.value].filter((each) => each !== null);

  // The read of the reading sessions of a book says nothing while that of the books says it.
  expect(notices()).toEqual(["readerReadingAwaited"]);
  release();
  await settled();
  expect(notices()).toEqual(["readerReadingOffline"]);
  app.scheduler.runNext();
  await settled();
  expect(asked).toBe(2);
});

const missing: readonly (readonly [string, (bookId: string) => Choices])[] = [
  ["no chosen reader", () => ({})],
  ["an unknown reader", () => ({ readerId: unknown })],
  ["no chosen book", () => ({ readerId: child.id })],
  ["a book of another reader", (bookId) => ({ readerId: child.id, book: { readerId: sibling.id, bookId } })],
  ["a book that the list lacks", () => ({ readerId: child.id, book: { readerId: child.id, bookId: unknown } })],
];

test.each(missing)(
  "SCREEN-104 with %s the path of a book shows the household screen, in one move",
  async (_name, choicesOf) => {
    const { server, bookId } = await household();
    const app = open(server, "/household/reader/book", choicesOf(bookId));
    await app.signIn();

    expect(app.logic.view.screen.value).toBe("household");
    expect(app.logic.navigation.route.value).toBe("household");
    expect(app.paths()).toEqual(["/", "/household"]);
    expect(app.seen).not.toContain("readerBooks");

    app.logic.navigation.back();
    await app.history.moved();
    expect(app.logic.view.screen.value).toBe("books");
  },
);

test.each([{}, { readerId: unknown }])(
  "SCREEN-104 without a known reader the path of the books shows the household screen",
  async (choices) => {
    const { server } = await household();
    const app = open(server, "/household/reader/books", choices);
    await app.signIn();

    expect(app.logic.view.screen.value).toBe("household");
    expect(app.paths()).toEqual(["/", "/household"]);
  },
);

test("SCREEN-104 a book that leaves the list while its screen shows gives the household screen", async () => {
  const { server, bookId } = await household();
  let gone = false;
  const listing: FakeCoreServer = {
    ...server,
    listBooksOfReader: async (readerId) => {
      const told = await server.listBooksOfReader(readerId);
      return gone && told.kind === "confirmed" ? { kind: "confirmed", data: [] } : told;
    },
  };
  const app = open(listing, "/household/reader/book", { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn();
  expect(app.logic.view.screen.value).toBe("readerBook");

  gone = true;
  await app.logic.wake();
  await app.history.moved();
  await settled();

  expect(app.logic.view.screen.value).toBe("household");
  expect(app.paths()).toEqual(["/", "/household"]);
});

test.each(bookPaths)("SCREEN-104 a reader on %s sees the books screen, and the history follows", async (path) => {
  const { server } = await household();
  const app = open(server, path, {});
  await app.signIn(child);

  expect(app.logic.view.screen.value).toBe("books");
  expect(app.paths()).toEqual(["/"]);
});

test.each(bookPaths)("SCREEN-104 signed out, %s stays until the parent signed in", async (path) => {
  const { server, bookId } = await household();
  const app = open(server, path, { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.logic.signIn.check();
  await settled();
  expect(app.history.entry().path).toBe(path);

  await app.signIn();
  expect(app.logic.view.screen.value).toBe(path === "/household/reader/book" ? "readerBook" : "readerBooks");
});

test("SCREEN-104 of everything on these screens the device keeps the two identifiers only", async () => {
  const { server, bookId } = await household();
  const storage = storageWith({ readerId: child.id });
  const written = new Map<string, string>();
  const app = open(server, "/household/reader", {}, {
    ...storage,
    setItem: (key, value) => {
      written.set(key, value);
      storage.setItem(key, value);
    },
  });
  await app.signIn();
  app.logic.navigation.open("readerBooks");
  await settled();
  app.logic.readerBooks.choose(bookId);
  await settled();

  expect(app.logic.view.screen.value).toBe("readerBook");
  expect(app.storage.getItem(`dogear.chosenReaderBook.${storyteller.id}`)).toBe(
    JSON.stringify({ readerId: child.id, bookId }),
  );
  const kept = JSON.stringify([...written]);
  expect(kept).not.toContain("The Fox");
  expect(kept).not.toContain("2026-03-13");
});

test("SCREEN-103 a reader who is signed in asks for nothing of the reading of a reader", async () => {
  const { server, bookId } = await household();
  let asked = 0;
  const counting: FakeCoreServer = {
    ...server,
    listBooksOfReader: async (readerId) => {
      asked += 1;
      return server.listBooksOfReader(readerId);
    },
    listReadingSessionsOfReader: async (readerId, page, book) => {
      asked += 1;
      return server.listReadingSessionsOfReader(readerId, page, book);
    },
  };
  const app = open(counting, "/household/reader", { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn(child);

  expect(asked).toBe(0);
});

test.each([
  ["/household/reader", "listReadingSessionsOfReader"],
  ["/household/reader/books", "listBooksOfReader"],
  ["/household/reader/book", "listReadingSessionsOfReader"],
] as const)("SCREEN-103 SCREEN-104 on %s an answer of not signed in shows the sign-in screen", async (path, operation) => {
  const { server, bookId } = await household();
  const expired: FakeCoreServer = { ...server, [operation]: async () => Promise.resolve({ kind: "notSignedIn" }) };
  const app = open(expired, path, { readerId: child.id, book: { readerId: child.id, bookId } });
  await app.signIn();

  expect(app.logic.view.screen.value).toBe("signIn");
});
