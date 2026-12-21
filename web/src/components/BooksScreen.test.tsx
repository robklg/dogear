import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { bookworm, device, deviceOfBookworm, enter, follow, fox, heading, openCheckBook, press, said, valueOf } from "../test/app";
import { fakeBookId } from "../test/fakes";

function books(): (string | null)[] {
  return screen.queryAllByRole("listitem").map((item) => item.textContent);
}

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

test("the books of the household are listed, each with a button to start reading", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en", hasCover: false };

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

test("SCREEN-007 the list shows the cover of a book that has one, and the title alone of a book that has none", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en", hasCover: true };

  await deviceOfBookworm([fox, hare]);

  const [foxItem, hareItem] = screen.getAllByRole("listitem");
  expect(covers(foxItem)).toEqual([]);
  expect(covers(hareItem)).toEqual([`/api/books/${hare.id}/cover`]);
  const image = hareItem?.querySelector("img");
  // The title is visible next to the cover, so the cover is decorative.
  expect(image?.getAttribute("alt")).toBe("");
});

test("a cover that does not load leaves no broken picture", async () => {
  const hare = { id: fakeBookId(2), title: "The Tortoise and the Hare", language: "en", hasCover: true };
  await deviceOfBookworm([fox, hare]);
  const image = screen.getAllByRole("listitem")[1]?.querySelector("img");

  fireEvent.error(image as Element);

  expect(image?.hidden).toBe(true);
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

  expect(await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(await heading("Books")).toBeDefined();
  expect(said()).toEqual({ statuses: ["The book is added."], alerts: [] });
  expect(server.books[1]).toMatchObject({ title: "The Tortoise and the Hare", language: "en" });

  await openCheckBook();
  expect(valueOf("Title")).toBe("");
  expect(said().statuses).toEqual([]);
});
