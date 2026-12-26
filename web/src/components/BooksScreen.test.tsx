import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { bookworm, device, deviceOfBookworm, enter, follow, fox, heading, openBook, openCheckBook, press, said, startReading, valueOf } from "../test/app";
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

test("SCREEN-010 the book added last is large with one action to open it, and the others are covers to choose", async () => {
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

test("SCREEN-010 a cover that a reader chooses becomes the large book, and starts nothing", async () => {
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

  // The large book is the one added last; the grid holds the other.
  expect(covers()).toEqual([`/api/books/${withCover.id}/cover`]);
  expect(plainTitles()).toEqual(["The Tortoise and the Hare", "The Fox and the Crow"]);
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
