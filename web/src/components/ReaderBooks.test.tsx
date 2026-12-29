// What a parent sees of a reader by day and by book, and the two notes of the account screen.
import { fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { locale, messages } from "../messages";
import { device, follow, heading, press } from "../test/app";
import type { FakeCoreServer } from "../test/fakes";
import { child, read, storyteller } from "../test/reader";

afterEach(() => {
  locale.value = "en";
});

async function openReader(reading: (server: FakeCoreServer) => Promise<unknown>) {
  const made = device([], storyteller);
  made.server.holdSignIn(child);
  await reading(made.server);
  made.server.holdSignIn(storyteller);
  const app = await made.open();
  await heading("Books");
  follow("The household");
  await heading("The household");
  follow("Bookworm Reader");
  await heading("Bookworm");
  return { ...made, ...app };
}

const FOX = "The Fox and the Crow";
const LION = "The Lion and the Mouse";

const haveRead = async (server: FakeCoreServer): Promise<void> => {
  for (const day of ["2026-03-01", "2026-03-13", "2026-03-14"]) {
    await read(server, child, { day, scanned: true });
  }
  await read(server, child, { day: "2026-03-14", title: LION, unfinished: true });
  await read(server, child, { day: "2026-01-02" });
};

const main = (): HTMLElement => screen.getByRole("main");

/** Once the screen says this. */
async function told(text: string): Promise<HTMLElement> {
  await waitFor(() => {
    expect(main().textContent).toContain(text);
  });
  return main();
}

async function openBooks(): Promise<void> {
  follow("See the books");
  await heading("Books of Bookworm");
  await told(FOX);
}

test("SCREEN-103 the screen of a reader lists the days under the ways to the books and the graphs", async () => {
  await openReader(haveRead);
  await screen.findByRole("heading", { level: 2, name: "The days" });

  const days = within(main()).getAllByRole("heading", { level: 3 });
  expect(days.map((each) => each.textContent)).toEqual(["Saturday, March 14", "Friday, March 13", "Sunday, March 1"]);
  const rows = within(main()).getAllByRole("listitem");
  expect(rows).toHaveLength(4);
  expect(rows.map((row) => row.textContent).join(" ")).toContain("Not finished yet.");
  expect(rows[0]?.textContent).toContain("20 min");
  for (const row of rows) {
    // A handed-in reading session opens (SCREEN-105), one that is not handed in does not.
    const isUnfinished = row.textContent.includes("Not finished yet.");
    expect(within(row).queryAllByRole("link")).toHaveLength(isUnfinished ? 0 : 1);
    expect(within(row).queryByRole("button")).toBeNull();
  }
  const text = main().textContent;
  expect(text.indexOf("See the books")).toBeLessThan(text.indexOf("See the graphs"));
  expect(text.indexOf("See the graphs")).toBeLessThan(text.indexOf("The days"));

  press("Show earlier days");
  await told("Friday, January 2");
  expect(within(main()).queryByRole("button", { name: "Show earlier days" })).toBeNull();
});

test("SCREEN-103 no reading in two weeks has its line, with the way to earlier days", async () => {
  await openReader(async (server) => read(server, child, { day: "2026-01-02" }));

  await told("No reading was saved in the last two weeks.");
  expect(within(main()).getByRole("button", { name: "Show earlier days" })).toBeDefined();
});

test("SCREEN-103 a reader without a reading session has one line and no days", async () => {
  await openReader(async () => Promise.resolve());

  await told("No reading saved yet.");
  expect(within(main()).queryByRole("heading", { level: 2 })).toBeNull();
  expect(main().textContent).not.toContain("two weeks");
});

test("SCREEN-104 the books of a reader and the reading sessions of one, and the way back", async () => {
  const { history, logic } = await openReader(haveRead);
  await openBooks();

  expect(history.entry().path).toBe("/household/reader/books");
  const books = within(main()).getAllByRole("heading", { level: 2 });
  expect(books.map((each) => each.textContent)).toEqual([LION, FOX]);
  expect(main().textContent).toContain("Aesop");
  expect(main().textContent).toContain("At page 12 of 48.");
  expect(main().textContent).toContain("No reading session in this book is finished yet.");
  expect(main().querySelector(".cover-title")).not.toBeNull();

  follow(`See the reading sessions in ${FOX}`);
  await heading(FOX);
  await screen.findByRole("heading", { level: 2, name: "The reading sessions" });
  expect(history.entry().path).toBe("/household/reader/book");
  expect(within(main()).getAllByRole("listitem")).toHaveLength(4);
  expect(main().textContent).toContain("Friday, January 2");
  expect(main().textContent).not.toContain("Not finished yet.");

  logic.navigation.back();
  await history.moved();
  await heading("Books of Bookworm");
  logic.navigation.back();
  await history.moved();
  await heading("Bookworm");
});

test("SCREEN-104 a book without a reading session has its line, and a reader without books one line", async () => {
  await openReader(async (server) => {
    server.holdSignIn(child);
    await server.addBook({ title: FOX, author: "Aesop", language: child.bookLanguages[0] ?? (null as never) });
    server.endSignIn();
  });
  await openBooks();
  follow(`See the reading sessions in ${FOX}`);
  await heading(FOX);

  await told("No reading saved in this book yet.");
});

test("SCREEN-104 a reader without books has one line", async () => {
  await openReader(async () => Promise.resolve());
  follow("See the books");
  await heading("Books of Bookworm");

  await told("Bookworm has no books yet.");
  expect(within(main()).queryByRole("table")).toBeNull();
});

/** Figures of the book and usual ones: an understanding below and a reading speed above what is usual. */
const withFigures = (server: FakeCoreServer): void => {
  const list = server.listBooksOfReader;
  server.listBooksOfReader = async (readerId) => {
    const told = await list(readerId);
    if (told.kind !== "confirmed") {
      return told;
    }
    const figures = [
      { key: "understanding", value: 60 },
      { key: "reading_speed", value: 130 },
      { key: "unknown_words_rate", value: 25 },
    ];
    const usualFigures = [
      { key: "understanding", value: 80 },
      { key: "reading_speed", value: 90 },
    ];
    return { kind: "confirmed", data: told.data.map((book) => ({ ...book, figures, usualFigures })) };
  };
};

test("SCREEN-104 a figure stands beside the usual one, with headers, and a missing one is a dash", async () => {
  await openReader(async (server) => {
    withFigures(server);
    await haveRead(server);
  });
  await openBooks();

  const table = within(main()).getByRole("table", { name: "How the reading goes" });
  expect(within(table).getAllByRole("columnheader").map((each) => each.textContent)).toEqual(["This book", "Usually"]);
  expect(within(table).getAllByRole("rowheader").map((each) => each.textContent)).toEqual([
    "understanding",
    "words a minute",
    "unknown words per 1,000 words",
  ]);
  const cells = within(table).getAllByRole("cell");
  expect(cells.map((cell) => cell.textContent).filter((text) => text !== "")).toEqual([
    "60%",
    "80%",
    "130",
    "90",
    "2.5",
    "–",
  ]);
  expect(within(table).getByRole("img", { name: "no figure" })).toBeDefined();
  expect(main().textContent).toContain("A dash: fewer than three reading sessions have this figure.");
  expect(main().textContent).toContain("“Usually” tells of the last ten reading sessions of Bookworm");
  // A figure below the usual one and one above it look the same.
  const looks = cells.filter((cell) => cell.textContent !== "").slice(0, 4).map((cell) => cell.className);
  expect(new Set(looks).size).toBe(1);
});

test("SCREEN-104 without any figure there is one line, no table and no word about what is usual", async () => {
  await openReader(haveRead);
  await openBooks();

  await told("Figures show once three reading sessions have them.");
  expect(within(main()).queryByRole("table")).toBeNull();
  expect(main().textContent).not.toContain("Usually");
});

const TO_YOU = { en: /\b(you|your|yours)\b/i, nl: /\b(je|jij|jou|jouw|jullie)\b/i };
const JUDGES = {
  en: /\b(easy|difficult|hard|good|bad|better|worse|slow|behind)\b/i,
  nl: /\b(makkelijk|moeilijk|goed|slecht|beter|slechter|langzaam|achter)\b/i,
};

/** The text of the screen with the names for assistive technology. */
function words(): string {
  const named = Array.from(main().querySelectorAll("[aria-label]"), (each) => each.getAttribute("aria-label"));
  return `${main().textContent} ${named.join(" ")}`;
}

test.each(["en", "nl"] as const)(
  "SCREEN-103 SCREEN-104 no text speaks to the parent as the reader or judges (%s)",
  async (language) => {
    const { logic, history } = await openReader(async (server) => {
      withFigures(server);
      await haveRead(server);
    });
    locale.value = language;
    const text = messages.value;
    await told(text.readerDaysTitle);
    let all = words();
    fireEvent.click(screen.getByRole("link", { name: text.readerBooksLink }));
    await told(FOX);
    all += words();
    logic.readerBooks.choose(logic.readerBooks.shown.value?.[1]?.id ?? "");
    await told(text.readerBookSessionsTitle);
    all += words();
    logic.navigation.back();
    await history.moved();

    expect(all).not.toMatch(TO_YOU[language]);
    expect(all).not.toMatch(JUDGES[language]);
  },
);

async function openAccount(account: typeof child, photosKeptDays?: number): Promise<HTMLElement | null> {
  const signedIn = photosKeptDays === undefined ? account : { ...account, photosKeptDays };
  const made = device([], signedIn);
  made.server.holdSignIn(signedIn);
  const app = await made.open();
  await heading("Books");
  follow("Your account");
  await heading("Your account");
  const note = Array.from(main().querySelectorAll<HTMLElement>(".part > .hint"), (each) => each.parentElement)[0];
  app.close();
  return note ?? null;
}

test("SCREEN-102 SCREEN-094 the two notes of the account screen are two paragraphs of one block", async () => {
  const both = await openAccount(child, 7);

  expect(Array.from(both?.children ?? [], (each) => each.tagName)).toEqual(["P", "P"]);
  expect(both?.textContent).toContain("A parent in your household");
  expect(both?.textContent).toContain("for 7 days");
});

test("SCREEN-102 SCREEN-094 a parent has no note about what a parent sees, and without photos no block", async () => {
  expect(await openAccount(storyteller)).toBeNull();
  expect((await openAccount(storyteller, 7))?.children).toHaveLength(1);
});
