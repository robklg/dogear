import { screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { locale } from "../messages";
import { knownLanguage } from "../mock/language";
import { deviceOfBookworm, enter, fox, heading, openBook, press, startReading, type Device, type OpenApp } from "../test/app";
import { fakeBookId, pagePhoto, settled } from "../test/fakes";

afterEach(() => {
  locale.value = "en";
});

const owl = { id: fakeBookId(3), title: "The Owl and the Pussycat", language: knownLanguage("en"), hasCover: false };
const WARNING = /Delete this book\?.*cannot be undone/;

/** Bookworm read for this many minutes, handed it in and is back at the books. */
async function readFor(minutes: number): Promise<Device & OpenApp> {
  const made = await deviceOfBookworm();
  await readAndReturn(made, minutes, fox.title);
  await openBook();
  return made;
}

/** From the books: read the current book for this many minutes, hand it in and return to the books. */
async function readAndReturn(made: Device & OpenApp, minutes: number, title: string): Promise<void> {
  await startReading(title);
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
}

test("SCREEN-042 a book is deleted only after a warning", async () => {
  const made = await deviceOfBookworm();
  await openBook();

  press("Delete this book");
  expect(screen.getByRole("main").textContent).toMatch(WARNING);
  press("Keep it");
  await settled();
  expect(made.server.books).toHaveLength(1);

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(made.server.books).toHaveLength(0);
  expect(await heading("Books")).toBeDefined();
  expect(made.history.entry().path).toBe("/");
});

test("SCREEN-042 a book with little read in it is deleted from its bookmark", async () => {
  const made = await readFor(5);

  press("Delete this book");
  press("Yes, delete it");

  expect(await heading("Books")).toBeDefined();
  expect(made.server.books).toHaveLength(0);
});

test("SCREEN-042 the questions of a deleted book give way to the books, not to those of another", async () => {
  const made = await deviceOfBookworm([owl, fox]);
  press("Choose The Owl and the Pussycat");
  await screen.findByRole("button", { name: "Open The Owl and the Pussycat" });
  await readAndReturn(made, 5, owl.title);
  press("Choose The Fox and the Crow");
  await screen.findByRole("button", { name: `Open ${fox.title}` });
  // The fox gets questions, so a page of it is photographed.
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.scanning.add(pagePhoto());
  await settled();
  press("Done");
  await heading("What did you read?");
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");
  press("Done");
  await heading("Books");
  await openBook();
  await waitFor(() => {
    made.scheduler.runNext();
    expect(screen.getByRole("button", { name: "Answer the questions" })).toBeDefined();
  });

  press("Delete this book");
  press("Yes, delete it");
  // Before the core server has answered.
  press("Answer the questions");
  await settled();

  expect(made.server.books).toHaveLength(1);
  expect(await heading("Books")).toBeDefined();
  expect(made.history.entry().path).toBe("/");
});

test("SCREEN-042 an unfinished reading session goes with its book", async () => {
  const made = await deviceOfBookworm();
  await startReading();
  press("Stop reading");
  await heading("Show your pages");
  press("Finish later");
  await heading("Books");
  press("Open");
  await heading(fox.title);

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(made.server.books).toHaveLength(0);
  expect(made.logic.reading.unfinished.value).toEqual([]);
  expect(await heading("Books")).toBeDefined();
});

test("SCREEN-042 reading that the core server does not have yet is not deleted with the book", async () => {
  const made = await deviceOfBookworm();
  made.server.goDown();
  await startReading();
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
  await openBook();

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
  await openBook();
  made.server.goDown();
  press("Delete this book");
  press("Yes, delete it");
  await settled();
  expect(screen.getByRole("main").textContent).toContain("try again");

  press("Back");
  await heading("Books");
  press("Choose The Owl and the Pussycat");
  await screen.findByRole("button", { name: "Open The Owl and the Pussycat" });
  await openBook("The Owl and the Pussycat");

  expect(screen.getByRole("main").textContent).not.toContain("try again");
});

test("SCREEN-042 without a connection the book stays and the screen says so", async () => {
  const made = await deviceOfBookworm();
  await openBook();
  made.server.goDown();

  press("Delete this book");
  press("Yes, delete it");
  await settled();

  expect(screen.getByRole("main").textContent).toContain("try again");
  expect(screen.getByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
});
