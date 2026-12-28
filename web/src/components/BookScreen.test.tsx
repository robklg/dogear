import { screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { bookStatistics, statisticsOf } from "../logic";
import { RETELLING } from "../mock/core-server";
import { locale, messages } from "../messages";
import { deviceOfBookworm, fox, heading, openBook, press, startReading, type Device, type OpenApp } from "../test/app";
import { pagePhoto, settled } from "../test/fakes";

const farShort = "You photographed 1 of the 48 pages. Did you read this book to the very end?";
const plain = "Did you read this book to the very end?";

afterEach(() => {
  locale.value = "en";
});

function main(): string {
  return screen.getByRole("main").textContent;
}

/** What each statistic of the screen shows, and its name. */
function statistics(): string[][] {
  return Array.from(document.querySelectorAll(".statistics > div")).map((entry) =>
    ["dd", "dt"].map((part) => entry.querySelector(part)?.textContent ?? ""),
  );
}

/** Bookworm read page 41 for twenty minutes, handed it in and is back at the books. */
async function readBefore(made: Device & OpenApp): Promise<Device & OpenApp> {
  // An open question would hold the retelling back.
  made.server.completeSummaries();
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.server.nextScanShows(41);
  made.logic.scanning.add(pagePhoto());
  await settled();
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await settled();
  made.logic.view.showBooks();
  await heading("Books");
  await settled();
  return made;
}

test("SCREEN-035 a book that was never read in opens on its screen, named by its title", async () => {
  await deviceOfBookworm([{ ...fox, author: "Aesop" }]);

  press("Open The Fox and the Crow");

  expect(await heading("The Fox and the Crow")).toBe(document.activeElement);
  expect(main()).toContain("Aesop");
  expect(main()).not.toContain("Last time");
  press("Start reading The Fox and the Crow");
  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-035 a book with a bookmark shows where the reader is, and reading starts from there", async () => {
  await readBefore(await deviceOfBookworm());

  await openBook();

  expect(main()).toContain("You are at page 41 of 48.");
  expect(main()).toContain("Last time");
  expect(main()).toContain("You read for 20 minutes.");
  expect(main()).toContain(RETELLING);
  press("Start reading The Fox and the Crow");
  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-036 the screen says that the retelling is being written, and offers to start reading", async () => {
  const made = await deviceOfBookworm();
  made.server.setRetellings("awaited");
  await readBefore(made);

  await openBook();

  expect(main()).toContain("What you read last time is being written down.");
  press("Start reading The Fox and the Crow");
  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-036 the screen says in Dutch that the retelling is being written", async () => {
  const made = await deviceOfBookworm();
  made.server.setRetellings("awaited");
  await readBefore(made);
  await openBook();

  locale.value = "nl";

  await waitFor(() => {
    expect(main()).toContain("Wat je de vorige keer las, wordt opgeschreven.");
  });
});

test("SCREEN-043 the screen shows the statistics that its list names, each a number with its name", async () => {
  const made = await readBefore(await deviceOfBookworm());

  await openBook();

  const section = await screen.findByRole("heading", { level: 2, name: "So far" });
  const answer = await made.server.getBookProgress(fox.id);
  const listed = answer.kind === "confirmed" ? statisticsOf(answer.data, bookStatistics, "en") : [];
  expect(statistics()).toEqual(listed.map(({ value, name }) => [value, messages.value[name]]));
  expect(statistics()).toContainEqual(["20 min", "reading time"]);
  expect(section).toBeDefined();
});

test("SCREEN-043 the statistics speak Dutch", async () => {
  await readBefore(await deviceOfBookworm());
  await openBook();
  await screen.findByRole("heading", { level: 2, name: "So far" });

  locale.value = "nl";

  expect(await screen.findByRole("heading", { level: 2, name: "Tot nu toe" })).toBeDefined();
  expect(statistics()).toContainEqual(["20 min", "leestijd"]);
});

test("SCREEN-043 without the core server there are no statistics, and reading starts all the same", async () => {
  const made = await readBefore(await deviceOfBookworm());
  made.server.goDown();

  await openBook();
  await settled();

  expect(screen.queryByRole("heading", { level: 2, name: "So far" })).toBeNull();
  press("Start reading The Fox and the Crow");
  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-043 a book without a reading session has no statistics", async () => {
  await deviceOfBookworm();

  await openBook();
  await settled();

  expect(screen.queryByRole("heading", { level: 2, name: "So far" })).toBeNull();
});

test("SCREEN-044 a book is recorded as finished only after a question, and its bookmark goes", async () => {
  const { server, clock } = await readBefore(await deviceOfBookworm());
  clock.advance(60_000);
  await openBook();

  press("I finished this book");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toContain(plain);
  });
  press("Not yet");
  await settled();
  expect(server.received.map(({ kind }) => kind)).not.toContain("finish");
  expect(main()).toContain("Last time");

  press("I finished this book");
  press("Yes, I finished it");
  await settled();

  expect(server.received.map(({ kind }) => kind)).toContain("finish");
  await heading("Great, you finished the book!");
  press("Back");
  await heading(fox.title);
  await settled();
  expect(main()).not.toContain("Last time");
  expect(screen.queryByRole("heading", { level: 2, name: "So far" })).toBeNull();
  expect(screen.getByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
});

test("SCREEN-045 the question names both numbers where few pages are read, and the reader may still finish", async () => {
  const { server } = await readBefore(await deviceOfBookworm());
  await openBook();
  await screen.findByRole("heading", { level: 2, name: "So far" });

  press("I finished this book");
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(farShort);
  });
  press("Yes, I finished it");
  await settled();

  expect(server.received.map(({ kind }) => kind)).toContain("finish");
});

test("SCREEN-045 without a page count the question names no number", async () => {
  const { pageCount: counted, ...withoutCount } = fox;
  await readBefore(await deviceOfBookworm([withoutCount]));
  await openBook();
  await screen.findByRole("heading", { level: 2, name: "So far" });

  press("I finished this book");

  expect(counted).toBe(48);
  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(plain);
  });
});

test("SCREEN-042 SCREEN-044 what ends or removes something is at the end of the screen, the deletion last", async () => {
  await deviceOfBookworm();
  await openBook();

  const actions = document.querySelectorAll(".end-actions button");
  expect(Array.from(actions).map((button) => button.textContent)).toEqual(["I finished this book", "Delete this book"]);
});

test("SCREEN-045 the screen of a submitted reading session counts its own pages before it asks", async () => {
  const made = await deviceOfBookworm();
  made.server.completeSummaries();
  await startReading();
  press("Stop reading");
  await heading("Show your pages");
  made.logic.scanning.add(pagePhoto());
  await settled();
  made.logic.reading.markScanned(true);
  made.logic.reading.changeDraft("A fox outwits a crow.");
  made.logic.reading.submit();
  await heading("Well done!");
  await settled();

  press("I finished this book");

  await waitFor(() => {
    expect(document.activeElement?.textContent).toBe(farShort);
  });
});
