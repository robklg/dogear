import { fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { bookworm, device, deviceOfBookworm, enter, follow, fox, heading, openBook, openCheckBook, press, said, startReading, stopReading, valueOf } from "../test/app";
import { fakeBookId } from "../test/fakes";
import { knownLanguage } from "../mock/language";

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: false };
const owl = { id: fakeBookId(3), title: "The Owl and the Pussycat", language: knownLanguage("en"), hasCover: false };

/** The titles that plain covers show, in the order of the page. */
function plainTitles(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll(".cover-title")).map((title) => title.textContent);
}

// A test that gives the document a view transition takes it away again.
afterEach(() => {
  Reflect.deleteProperty(document, "startViewTransition");
});

test("SCREEN-010 the book added last is large with one action to open it, and the others are spines to choose", async () => {
  await deviceOfBookworm([fox, hare, owl]);

  expect(screen.getAllByRole("button", { name: /^Open ./ }).map((button) => button.getAttribute("aria-label"))).toEqual([
    "Open The Owl and the Pussycat",
  ]);
  expect(screen.getByRole("button", { name: "Open" })).toBeDefined();
  expect(screen.queryByRole("button", { name: /^Start reading/ })).toBeNull();
  // What is done with one book is on its own screen.
  expect(screen.queryByRole("button", { name: "I finished this book" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Delete this book" })).toBeNull();
  expect(screen.getByRole("heading", { level: 2, name: "The Owl and the Pussycat" })).toBeDefined();
  expect(screen.getByRole("heading", { level: 2, name: "Other books" })).toBeDefined();
  expect(screen.getAllByRole("button", { name: /^Choose/ }).map((button) => button.getAttribute("aria-label"))).toEqual([
    "Choose The Fox and the Crow",
    "Choose The Tortoise and the Hare",
  ]);
  expect(screen.getByRole("link", { name: "Add a book" }).getAttribute("href")).toBe("/books/find");
  expect(said().statuses).toEqual([]);
});

test("SCREEN-002 SCREEN-028 a reader who opens the app in an outage sees the books, is told so and starts reading", async () => {
  const { server, open, close } = await deviceOfBookworm([fox, owl]);
  close();
  server.goDown();

  await open();

  await heading("Books");
  expect(screen.getByRole("button", { name: "Choose The Fox and the Crow" })).toBeDefined();
  expect(said().statuses).toEqual(["The app cannot reach its server. You can still start reading."]);
  expect(screen.getByRole("link", { name: "Your account" })).toBeDefined();
  await startReading("The Owl and the Pussycat");
  expect(screen.getByRole("main").textContent).toContain("The Owl and the Pussycat");
});

test("SCREEN-028 in an outage each screen has its way back to the books", async () => {
  const { server, open, close } = await deviceOfBookworm();
  close();
  server.goDown();
  await open();
  await openCheckBook();

  press("Back");
  await heading("Find your book");
  press("Back");
  await heading("Books");
  follow("Your account");
  await heading("Your account");
  press("Back");
  await heading("Books");
});

test("SCREEN-010 a spine that a reader chooses becomes the large book, and starts nothing", async () => {
  await deviceOfBookworm([fox, hare, owl]);

  press("Choose The Fox and the Crow");

  expect(await screen.findByRole("button", { name: "Open The Fox and the Crow" })).toBeDefined();
  expect(screen.queryByRole("button", { name: "Open The Owl and the Pussycat" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Choose The Fox and the Crow" })).toBeNull();
  expect(screen.getByRole("button", { name: "Choose The Owl and the Pussycat" })).toBeDefined();
  expect(screen.getByRole("heading", { level: 1, name: "Books" })).toBeDefined();
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2, name: "The Fox and the Crow" }));
});

test("SCREEN-010 the focus reaches the title of the new large book once the title shows it", async () => {
  await deviceOfBookworm([fox, hare, owl]);
  // What the focused element says at the moment it takes the focus.
  const saidWhenFocused: (string | null)[] = [];
  const focus = vi.spyOn(HTMLElement.prototype, "focus").mockImplementation(function (this: HTMLElement) {
    saidWhenFocused.push(this.textContent);
  });

  press("Choose The Fox and the Crow");
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });

  focus.mockRestore();
  expect(saidWhenFocused).toEqual(["The Fox and the Crow"]);
});

test("SCREEN-010 the book that a reader chose is large after a reload", async () => {
  const { open, close } = await deviceOfBookworm([fox, hare, owl]);
  press("Choose The Fox and the Crow");
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });

  close();
  await open();

  expect(await screen.findByRole("button", { name: "Open The Fox and the Crow" })).toBeDefined();
});

test("SCREEN-010 the cover and the primary action open the screen of the large book, and start no timer", async () => {
  const { logic } = await deviceOfBookworm([fox, hare]);

  for (const name of ["Open The Tortoise and the Hare", "Open"]) {
    press(name);
    expect(await heading("The Tortoise and the Hare")).toBeDefined();
    expect(logic.reading.session.value.kind).toBe("none");
    press("Back");
    await heading("Books");
  }
});

test("a household with one book has no other books, and still a link to add one", async () => {
  await deviceOfBookworm([fox]);

  expect(screen.getByRole("button", { name: "Open The Fox and the Crow" })).toBeDefined();
  expect(screen.queryByRole("heading", { level: 2, name: "Other books" })).toBeNull();
  expect(screen.queryByRole("button", { name: /^Choose/ })).toBeNull();
  expect(screen.getByRole("link", { name: "Add a book" })).toBeDefined();
});

test("a household without books is invited to add the first one", async () => {
  await deviceOfBookworm([]);

  expect(await screen.findByRole("heading", { level: 2, name: "Which book are you reading?" })).toBeDefined();
  expect(screen.getByRole("main").textContent).toContain("There are no books yet. Add the book you are reading.");
  expect(screen.queryByRole("button", { name: /^Open/ })).toBeNull();
  expect(said().statuses).toEqual([]);

  press("Add your book");

  expect(await heading("Find your book")).toBeDefined();
});

test("books that the core server does not give are told, and listed when it gives them", async () => {
  const { server, open } = device();
  server.holdSignIn(bookworm);
  // The core server says who is signed in, and is unreachable from then on.
  server.pause();
  const opening = open();
  server.resume();
  server.goDown();
  const { scheduler } = await opening;
  await heading("Books");
  await waitFor(() => {
    expect(said().statuses).toEqual(["The app cannot get the books right now. It keeps trying."]);
  });
  // A reader can still add a book. An empty cover keeps the place of the large book, and says nothing.
  expect(screen.getByRole("link", { name: "Add a book" })).toBeDefined();
  expect(screen.queryByRole("button", { name: /^Open/ })).toBeNull();
  expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
  expect(document.querySelector(".current-book")?.getAttribute("aria-hidden")).toBe("true");

  server.comeUp();
  scheduler.runNext();

  expect(await screen.findByRole("button", { name: "Open The Fox and the Crow" })).toBeDefined();
  expect(screen.getByRole("link", { name: "Add a book" })).toBeDefined();
  expect(said().statuses).toEqual([]);
});

test("SCREEN-007 a book shows its picture where it has one, and a plain cover with its title where it has none", async () => {
  const withCover = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: true };

  await deviceOfBookworm([fox, withCover]);

  // The large book is the one added last; the other is a spine, which shows no cover.
  expect(covers()).toEqual([`/api/books/${withCover.id}/cover`]);
  expect(plainTitles()).toEqual(["The Tortoise and the Hare"]);
  const image = document.querySelector("img");
  // The title is beside the cover as text, so the picture is decorative.
  expect(image?.getAttribute("alt")).toBe("");
  expect(document.querySelector(".cover-title")?.getAttribute("aria-hidden")).toBe("true");
});

test("SCREEN-007 a cover that does not load leaves the plain cover", async () => {
  const withCover = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: knownLanguage("en"), hasCover: true };
  await deviceOfBookworm([fox, withCover]);
  const image = document.querySelector("img");

  fireEvent.error(image as Element);

  expect(image?.hidden).toBe(true);
  expect(plainTitles()).toContain("The Tortoise and the Hare");
});

test("the books have a link to find a book, and no form of their own", async () => {
  await deviceOfBookworm();

  const link = screen.getByRole("link", { name: "Add a book" });
  expect(link.getAttribute("href")).toBe("/books/find");
  expect(screen.queryByRole("form")).toBeNull();
  expect(screen.queryByLabelText("Title")).toBeNull();

  follow("Add a book");

  expect(await heading("Find your book")).toBeDefined();
});

test("a reader adds a book, sees it in the list and is told, and finds the form empty the next time", async () => {
  const { server } = await deviceOfBookworm();
  await openCheckBook();
  enter("Title", "The Tortoise and the Hare");
  press("Add book");

  expect(await screen.findByRole("button", { name: "Open The Tortoise and the Hare" })).toBeDefined();
  expect(await heading("Books")).toBeDefined();
  expect(said()).toEqual({ statuses: ["The book is added."], alerts: [] });
  expect(server.books[1]).toMatchObject({ title: "The Tortoise and the Hare", language: knownLanguage("en") });

  await openCheckBook();
  expect(valueOf("Title")).toBe("");
  expect(said().statuses).toEqual([]);
});

test("SCREEN-011 'Start reading' opens the reading screen inside a view transition where the browser has one", async () => {
  const startViewTransition = vi.fn((update: () => Promise<void>) => {
    void update();
    return {};
  });
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  Object.defineProperty(document, "startViewTransition", { configurable: true, value: startViewTransition });
  await deviceOfBookworm();
  await openBook();
  startViewTransition.mockClear();

  press("Start reading The Fox and the Crow");

  expect(await heading("You are reading")).toBe(document.activeElement);
  expect(document.querySelector(".session-book .cover-title")?.textContent).toBe("The Fox and the Crow");
  expect(startViewTransition).toHaveBeenCalledTimes(1);
});

test("SCREEN-011 'Start reading' opens the reading screen at once for a device that asks for reduced motion", async () => {
  const startViewTransition = vi.fn();
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  Object.defineProperty(document, "startViewTransition", { configurable: true, value: startViewTransition });
  await deviceOfBookworm();
  await openBook();

  press("Start reading The Fox and the Crow");

  expect(await heading("You are reading")).toBe(document.activeElement);
  expect(startViewTransition).not.toHaveBeenCalled();
});

/** The shelf with this heading, or null. */
function shelf(name: string): HTMLElement | null {
  return screen.queryByRole("region", { name });
}

/** The titles of the books that a shelf offers to choose. */
function onShelf(name: string): (string | null)[] {
  const region = shelf(name);
  return region === null
    ? []
    : within(region)
        .getAllByRole("button", { name: /^Choose/ })
        .map((button) => button.getAttribute("aria-label"));
}

/** The names for motion of the elements of the page that have one. */
function movingNames(): string[] {
  return Array.from(document.querySelectorAll<HTMLElement>("*"))
    .map((element) => element.style.getPropertyValue("--moves-as"))
    .filter((name) => name !== "");
}

/** The element that moves as the book, or null. */
function moving(bookId: string): Element | null {
  return (
    Array.from(document.querySelectorAll<HTMLElement>("*")).find(
      (element) => element.style.getPropertyValue("--moves-as") === `book-${bookId}`,
    ) ?? null
  );
}

/** A device that moves, with a browser that can, and what it was asked to move. */
function movingDevice(reducedMotion = false): ReturnType<typeof vi.fn> {
  const startViewTransition = vi.fn((update: () => Promise<void>) => {
    void update();
    return {};
  });
  vi.stubGlobal("matchMedia", () => ({ matches: !reducedMotion }));
  Object.defineProperty(document, "startViewTransition", { configurable: true, value: startViewTransition });
  return startViewTransition;
}

/** The app on the books screen, after the reader finished these books. */
async function booksWithFinished(...finished: { readonly id: string; readonly title: string }[]) {
  const made = device([fox, hare, owl]);
  made.server.holdSignIn(bookworm);
  for (const [at, book] of finished.entries()) {
    await made.server.finishBook(book.id, { finishedAt: `2026-03-14T1${String(at)}:00:00.000Z` });
  }
  const app = await made.open();
  await screen.findByRole("region", { name: "Finished books" });
  return { ...made, ...app };
}

test("SCREEN-010 a spine of either shelf makes its book current and starts nothing", async () => {
  const { logic } = await booksWithFinished(hare);

  for (const title of [fox.title, hare.title]) {
    press(`Choose ${title}`);
    expect(await screen.findByRole("button", { name: `Open ${title}` })).toBeDefined();
    expect(logic.reading.session.value.kind).toBe("none");
    expect(screen.getByRole("heading", { level: 1, name: "Books" })).toBeDefined();
  }
});

test("SCREEN-010 a spine of either shelf tells an unfinished reading session, with a ribbon", async () => {
  const made = device([fox, hare, owl]);
  made.server.holdSignIn(bookworm);
  await made.server.finishBook(hare.id, { finishedAt: "2026-03-14T10:00:00.000Z" });
  for (const [at, book] of [fox, hare].entries()) {
    const startedAt = "2026-03-14T16:00:00.000Z";
    const session = `00000000-0000-4000-8000-0000000000e${String(at)}`;
    await made.server.startReadingSession(session, { bookId: book.id, startedAt });
  }
  await made.open();

  for (const title of [fox.title, hare.title]) {
    const button = await screen.findByRole("button", { name: `Choose ${title}, with an unfinished reading session` });
    expect(button.querySelector(".unfinished-mark")).not.toBeNull();
  }
});

test("SCREEN-047 a press moves the chosen book from its spine to the place of the current book, in one transition", async () => {
  const startViewTransition = movingDevice();
  await deviceOfBookworm([fox, hare, owl]);
  const spine = screen.getByRole("button", { name: "Choose The Fox and the Crow" });
  expect(spine.contains(moving(fox.id))).toBe(true);
  startViewTransition.mockClear();

  press("Choose The Fox and the Crow");

  const cover = (await screen.findByRole("button", { name: "Open The Fox and the Crow" })).querySelector(".cover");
  expect(moving(fox.id)).toBe(cover);
  expect(screen.getByRole("button", { name: "Choose The Owl and the Pussycat" }).contains(moving(owl.id))).toBe(true);
  expect(startViewTransition).toHaveBeenCalledTimes(1);
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 2, name: fox.title }));
});

test("SCREEN-047 the ribbon of an unfinished reading session moves with its book, on the spine and on the cover", async () => {
  movingDevice();
  const made = device([fox, hare, owl]);
  made.server.holdSignIn(bookworm);
  const session = "00000000-0000-4000-8000-0000000000e1";
  await made.server.startReadingSession(session, { bookId: fox.id, startedAt: "2026-03-14T16:00:00.000Z" });
  await made.open();
  const choose = `Choose ${fox.title}, with an unfinished reading session`;
  await screen.findByRole("button", { name: choose });
  expect(moving(fox.id)?.querySelector(".unfinished-mark")).not.toBeNull();

  press(choose);

  await screen.findByRole("heading", { level: 2, name: fox.title });
  await waitFor(() => {
    expect(moving(fox.id)?.matches(".cover")).toBe(true);
  });
  expect(moving(fox.id)?.querySelector(".unfinished-mark")).not.toBeNull();
});

test("SCREEN-047 the spine of the earlier current book is marked, so that it moves before the shelf", async () => {
  await deviceOfBookworm([fox, hare, owl]);
  const current = () => screen.getByRole("button", { name: /^Open / }).getAttribute("aria-label")?.replace("Open ", "") ?? "";

  // The second choice takes the mark from the spine that the first one marked.
  for (const title of [fox.title, hare.title]) {
    const earlier = current();
    press(`Choose ${title}`);
    await screen.findByRole("button", { name: `Open ${title}` });

    const marked = document.querySelectorAll('.book-spine[data-left="true"]');
    expect(marked).toHaveLength(1);
    expect(screen.getByRole("button", { name: `Choose ${earlier}` }).contains(marked[0] ?? null)).toBe(true);
  }
});

test("SCREEN-047 each name for motion is on the page once, also with an unsaved reading session listed", async () => {
  const { server, clock } = await deviceOfBookworm([hare, fox]);
  server.rejectNext("start", "reading_session_conflict");
  await startReading();
  clock.advance(20 * 60_000);
  await stopReading();
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  press("Done");
  await heading("Books");
  await screen.findByRole("region", { name: "Not saved yet" });

  expect(movingNames().sort()).toEqual([`book-${fox.id}`, `book-${hare.id}`].sort());
});

test.each([
  { where: "a device that asks for reduced motion", reducedMotion: true, transitions: true },
  { where: "a browser without view transitions", reducedMotion: false, transitions: false },
])("SCREEN-011 on $where a press on a spine changes the book at once", async ({ reducedMotion, transitions }) => {
  const startViewTransition = movingDevice(reducedMotion);
  if (!transitions) {
    Reflect.deleteProperty(document, "startViewTransition");
  }
  await deviceOfBookworm([fox, hare]);

  press("Choose The Fox and the Crow");

  expect(await screen.findByRole("button", { name: "Open The Fox and the Crow" })).toBeDefined();
  expect(startViewTransition).not.toHaveBeenCalled();
});

test("SCREEN-048 a finished book stands on a shelf of its own with the statistics of its reading", async () => {
  const made = device([fox, hare, owl]);
  made.server.holdSignIn(bookworm);
  const session = "00000000-0000-4000-8000-0000000000e1";
  await made.server.startReadingSession(session, { bookId: hare.id, startedAt: "2026-03-14T16:00:00.000Z" });
  await made.server.stopReading(session, { stoppedAt: "2026-03-14T16:20:00.000Z" });
  await made.server.submitSummary(session, { text: "A hare.", writtenAt: "2026-03-14T16:25:00.000Z" });
  await made.server.finishBook(hare.id, { finishedAt: "2026-03-14T16:30:00.000Z" });
  await made.server.finishBook(fox.id, { finishedAt: "2026-03-14T17:00:00.000Z" });

  await made.open();
  await screen.findByRole("region", { name: "Finished books" });

  expect(onShelf("Finished books")).toEqual(["Choose The Fox and the Crow", "Choose The Tortoise and the Hare"]);
  expect(shelf("Other books")).toBeNull();
  // The link to add a book stays.
  expect(screen.getByRole("link", { name: "Add a book" })).toBeDefined();
  expect(screen.queryByRole("heading", { level: 2, name: "Other books" })).toBeNull();
  const [first, second] = within(screen.getByRole("region", { name: "Finished books" })).getAllByRole("listitem");
  expect(first?.querySelector("dl")).toBeNull();
  expect(second?.textContent).toContain("reading time20 min");
  expect(second?.textContent).toContain("reading session1");
});

test("SCREEN-048 without a finished book there is no shelf for them", async () => {
  await deviceOfBookworm([fox, hare]);

  expect(shelf("Finished books")).toBeNull();
  expect(screen.queryByRole("heading", { name: "Finished books" })).toBeNull();
  expect(onShelf("Other books")).toEqual(["Choose The Fox and the Crow"]);
});

test("SCREEN-048 a book finished on its own screen stands there once another is chosen, also after a reload in an outage", async () => {
  const { server, open, close } = await deviceOfBookworm([hare, fox]);
  await openBook();
  press("I finished this book");
  press("Yes, I finished it");
  await heading("Great, you finished the book!");
  press("Done");
  await heading("Books");
  // It is the current book still, which stands on no shelf.
  expect(shelf("Finished books")).toBeNull();

  press("Choose The Tortoise and the Hare");

  await screen.findByRole("region", { name: "Finished books" });
  expect(onShelf("Finished books")).toEqual(["Choose The Fox and the Crow"]);
  close();
  server.goDown();
  await open();
  await screen.findByRole("region", { name: "Finished books" });
  expect(onShelf("Finished books")).toEqual(["Choose The Fox and the Crow"]);
});
