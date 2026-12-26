import { screen } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { locale } from "../messages";
import { knownLanguage } from "../mock/language";
import { deviceOfBookworm, fox, heading, press, type Device, type OpenApp } from "../test/app";
import { fakeBookId, settled } from "../test/fakes";

afterEach(() => {
  locale.value = "en";
});

const START = "Start reading The Fox and the Crow";
const owl = { id: fakeBookId(3), title: "The Owl and the Pussycat", language: knownLanguage("en"), hasCover: false };
const WARNING = /Delete this book\?.*cannot be undone/;

/** Bookworm read for this many minutes, handed it in and is back at the books. */
async function readFor(minutes: number): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  press(START);
  await heading("You are reading");
  made.clock.advance(minutes * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await settled();
  made.logic.view.showBooks();
  await heading("Books");
  await settled();
  press("Open The Fox and the Crow");
  await heading("Where you are");
  return made;
}

test("SCREEN-042 a book is deleted only after a warning", async () => {
  const made = await deviceOfBookworm();

  press("Delete this book");
  expect(screen.getByRole("main").textContent).toMatch(WARNING);
  press("Keep it");
  await settled();
  expect(made.server.books).toHaveLength(1);

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(made.server.books).toHaveLength(0);
  expect(screen.queryByRole("button", { name: START })).toBeNull();
});

test("SCREEN-042 a book with little read in it is deleted from its bookmark", async () => {
  const made = await readFor(5);

  press("Delete this book");
  press("Yes, delete it");

  expect(await heading("Books")).toBeDefined();
  expect(made.server.books).toHaveLength(0);
});

test("SCREEN-042 an unfinished reading session goes with its book", async () => {
  const made = await deviceOfBookworm();
  press(START);
  await heading("You are reading");
  press("Stop reading");
  await heading("Show your pages");
  press("Finish later");
  await heading("Books");

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(made.server.books).toHaveLength(0);
  expect(made.logic.reading.unfinished.value).toEqual([]);
  expect(screen.queryByRole("button", { name: START })).toBeNull();
});

test("SCREEN-042 reading that the core server does not have yet is not deleted with the book", async () => {
  const made = await deviceOfBookworm();
  made.server.goDown();
  press(START);
  await heading("You are reading");
  made.clock.advance(45 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await settled();
  made.logic.view.showBooks();
  await heading("Books");
  made.server.comeUp();

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(made.server.books).toHaveLength(1);
  expect(made.logic.reading.sessions.value).toHaveLength(1);
});

test("SCREEN-042 the screen says why a book stays", async () => {
  const made = await readFor(31);

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(screen.getByRole("main").textContent).toContain("Too much is read in this book to delete it.");
  expect(made.server.books).toHaveLength(1);
});

test("SCREEN-042 the reason a book stays is not said at another book", async () => {
  const made = await deviceOfBookworm([owl, fox]);
  made.server.goDown();
  press("Delete this book");
  press("Yes, delete it");
  await settled();
  expect(screen.getByRole("main").textContent).toContain("try again");

  press("Choose The Owl and the Pussycat");
  await screen.findByRole("button", { name: "Start reading The Owl and the Pussycat" });

  expect(screen.getByRole("main").textContent).not.toContain("try again");
});

test("SCREEN-042 without a connection the book stays and the screen says so", async () => {
  const made = await deviceOfBookworm();
  made.server.goDown();

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(screen.getByRole("main").textContent).toContain("try again");
  expect(screen.getByRole("button", { name: START })).toBeDefined();
});
