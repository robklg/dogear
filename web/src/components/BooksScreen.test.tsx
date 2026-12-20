import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  bookworm,
  choose,
  device,
  deviceOfBookworm,
  enter,
  fox,
  heading,
  press,
  said,
  submitIsHandled,
  valueOf,
} from "../test/app";
import { fakeBookId, settled } from "../test/fakes";

const pageCountLabel = "Number of pages (you can skip this)";

function bookForm(): string[] {
  return [valueOf("Title"), valueOf("Language"), valueOf(pageCountLabel)];
}

function fillBookForm(): void {
  enter("Title", "The Tortoise and the Hare");
  choose("Language", "French");
  enter(pageCountLabel, "32");
}

function books(): (string | null)[] {
  return screen.queryAllByRole("listitem").map((item) => item.textContent);
}

test("the books of the household are listed, each with a button to start reading", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en" };

  await deviceOfBookworm([fox, hare]);

  expect(books()).toEqual(["The Fox and the CrowStart reading", "The Tortoise and the HareStart reading"]);
  expect(screen.getByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
  expect(screen.getByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(said().statuses).toEqual([]);
});

test("a household without books is told to add one", async () => {
  await deviceOfBookworm([]);

  await waitFor(() => {
    expect(said().statuses).toEqual(["There are no books yet. Add the book you are reading."]);
  });
  expect(books()).toEqual([]);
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

  server.comeUp();
  scheduler.runNext();

  expect(await screen.findByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
  expect(said().statuses).toEqual([]);
});

test("a reader starts to read a book of the list", async () => {
  await deviceOfBookworm();

  press("Start reading The Fox and the Crow");

  expect(await heading("You are reading")).toBeDefined();
});

test("the form to add a book offers its languages by name, and starts in the language of the locale", async () => {
  await deviceOfBookworm();

  expect(screen.getByRole("form", { name: "Add a book" })).toBeDefined();
  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
    "Dutch",
    "English",
    "French",
    "German",
  ]);
  expect(bookForm()).toEqual(["", "en", ""]);
});

test("a reader adds a book, sees it in the list and finds the form empty", async () => {
  const { server } = await deviceOfBookworm();
  fillBookForm();

  press("Add book");

  expect(await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(said()).toEqual({ statuses: ["The book is added."], alerts: [] });
  expect(bookForm()).toEqual(["", "en", ""]);
  expect(server.books[1]).toMatchObject({ title: "The Tortoise and the Hare", language: "fr", pageCount: 32 });
});

test("SCREEN-005 a book that the core server does not answer stays in the form, with a message", async () => {
  const { server } = await deviceOfBookworm();
  fillBookForm();
  server.goDown();

  press("Add book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "fr", "32"]);

  server.comeUp();
  press("Add book");
  expect(await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(server.books).toHaveLength(2);
});

test("a page count that is no whole number is told, and the book is not sent", async () => {
  const { server } = await deviceOfBookworm();
  const pageCount = screen.getByLabelText<HTMLInputElement>(pageCountLabel);
  expect([pageCount.type, pageCount.inputMode]).toEqual(["text", "numeric"]);
  enter("Title", "The Tortoise and the Hare");
  enter(pageCountLabel, "many");

  press("Add book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["That number of pages cannot be right. Check it."]);
  });
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "en", "many"]);
  expect(server.books).toEqual([fox]);
});

test("the form to add a book says on its button that it waits for its answer, and that the button is not available", async () => {
  const { server } = await deviceOfBookworm();
  expect(screen.getByRole("button", { name: "Add book" }).getAttribute("aria-disabled")).toBe("false");
  fillBookForm();
  server.pause();

  press("Add book");

  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Adding the book…" }).getAttribute("aria-disabled")).toBe("true");
  });
  server.resume();
  expect(await screen.findByRole("button", { name: "Add book" })).toBeDefined();
  expect(server.books).toHaveLength(2);
});

test("the app handles the form to add a book, so the browser does not send it and load the page again", async () => {
  await deviceOfBookworm();

  expect(submitIsHandled("Add a book")).toBe(true);
});

test("the books, the form and the focus stay while the core server confirms the same account once more", async () => {
  const { server, logic } = await deviceOfBookworm();
  const title = screen.getByLabelText("Title");
  title.focus();
  fillBookForm();
  server.pause();

  // The page returns from the back/forward cache.
  const confirmed = logic.storageChanged(null);
  await settled();
  expect(await heading("Books")).toBeDefined();
  server.resume();
  await confirmed;
  await settled();

  expect(await heading("Books")).toBeDefined();
  expect(document.activeElement).toBe(title);
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "fr", "32"]);
  expect(screen.getByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
});

test("a book that the core server rejects is told with the message of the code", async () => {
  const { server } = await deviceOfBookworm();
  server.rejectNextBook("book_title_blank");

  press("Add book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book."]);
  });
});
