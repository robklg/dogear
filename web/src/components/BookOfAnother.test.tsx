// A parent sees the books of the readers, and reads in a book of their own (SCREEN-096, SCREEN-097).
import { screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import type { Account, Book } from "../logic";
import { knownLanguage } from "../mock/language";
import { locale, messages } from "../messages";
import {
  bookworm,
  device,
  fox,
  heading,
  openBook,
  press,
  pressWithFocus,
  startReading,
  valueOf,
  type Device,
  type OpenApp,
} from "../test/app";
import { fakeBookId, settled } from "../test/fakes";

const parent: Account = {
  ...bookworm,
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  goals: [],
};
const hare: Book = { id: fakeBookId(2), title: "The Hare and the Tortoise", language: knownLanguage("en"), hasCover: false };

const theirs = "Choose The Fox and the Crow. A book of Bookworm";
const hint = "Do you want to read it too? Then add it as a book of your own.";
const started = "2026-03-14T15:00:00.000Z";

afterEach(() => {
  locale.value = "en";
});

function main(): string {
  return screen.getByRole("main").textContent;
}

function button(name: string | RegExp): HTMLElement | null {
  return screen.queryByRole("button", { name });
}

/** The parent's device on the books screen. The fox, and every other book given, is bookworm's. */
async function parentAtBooks(
  books: readonly Book[] = [fox],
  owned: (made: Device) => void = ({ server }) => {
    for (const book of books) {
      server.giveBook(book.id, bookworm);
    }
  },
): Promise<Device & OpenApp> {
  const made = device(books, parent);
  owned(made);
  made.server.holdSignIn(parent);
  const app = await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: /^Open / });
  return { ...made, ...app };
}

/** The parent read in the fox for twenty minutes while it was their own, and then it is bookworm's. */
async function readBeforeItWasTheirs(end: "stop" | "handIn"): Promise<Device & OpenApp> {
  const made = await parentAtBooks([fox], ({ server }) => {
    server.giveBook(fox.id, parent);
  });
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  if (end === "handIn") {
    made.logic.reading.markScanned(true);
    made.logic.reading.submit();
  } else {
    press("Finish later");
  }
  await settled();
  made.server.giveBook(fox.id, bookworm);
  made.close();
  const app = await made.open();
  app.logic.view.showBooks();
  await heading("Books");
  await settled();
  return { ...made, ...app };
}

/** From the books to the screen of the fox, which has an unfinished reading session. */
async function openUnfinished(): Promise<void> {
  press(`Open ${fox.title}, with an unfinished reading session`);
  await heading(fox.title);
  await screen.findByRole("heading", { level: 2, name: "Go on reading?" });
}

test("SCREEN-096 the books screen and the book screen name the account of a book of another one", async () => {
  await parentAtBooks();

  expect(main()).toContain("A book of Bookworm");
  await openBook();

  expect(main()).toContain("A book of Bookworm");
});

/** Have the core server name these accounts for each book, as for one that several share or that nobody has. */
function listedAsOf(...names: readonly string[]): (made: Device) => void {
  return ({ server }) => {
    const { listBooks } = server;
    server.listBooks = async () => {
      const listed = await listBooks();
      return listed.kind === "confirmed"
        ? { ...listed, data: listed.data.map((book) => ({ ...book, belongsTo: names })) }
        : listed;
    };
  };
}

test("SCREEN-096 the names of two accounts are a list in words, in both languages", async () => {
  await parentAtBooks([fox], listedAsOf("Bookworm", "Owl"));
  expect(main()).toContain("A book of Bookworm and Owl");

  locale.value = "nl";

  await waitFor(() => {
    expect(main()).toContain("Een boek van Bookworm en Owl");
  });
});

test("SCREEN-096 a book that nobody has any more says so, on both screens and at its spine", async () => {
  await parentAtBooks([fox, hare], listedAsOf());

  expect(main()).toContain("Nobody has this book any more");
  expect(button("Choose The Fox and the Crow. Nobody has this book any more")).not.toBeNull();
  await openBook(hare.title);
  expect(main()).toContain("Nobody has this book any more");
});

test("SCREEN-096 a book of one's own has no line", async () => {
  await parentAtBooks([fox], ({ server }) => {
    server.giveBook(fox.id, parent);
  });

  expect(main()).not.toContain("A book of");
  await openBook();
  expect(main()).not.toContain("A book of");
});

test("SCREEN-096 SCREEN-097 a reader's book and the parent's copy are two spines with names of their own", async () => {
  const made = await parentAtBooks([fox, { ...hare, title: fox.title }], ({ server }) => {
    server.giveBook(fox.id, bookworm);
    server.giveBook(hare.id, parent);
  });

  expect(button(theirs)).not.toBeNull();
  press(theirs);
  await waitFor(() => {
    expect(button("Choose The Fox and the Crow")).not.toBeNull();
  });
  made.close();
});

test("SCREEN-096 the name of a spine says whose book it is also with an unfinished reading session", async () => {
  const made = await readBeforeItWasTheirs("stop");
  await made.server.addBook({ title: "The Owl", language: knownLanguage("en") });
  made.close();
  await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: "Choose The Owl" });
  press("Choose The Owl");

  await waitFor(() => {
    expect(
      button("Choose The Fox and the Crow, with an unfinished reading session. A book of Bookworm"),
    ).not.toBeNull();
  });
});

test("SCREEN-097 adding a book of another account fills the form, and the copy is read at once", async () => {
  const covered: Book = { ...fox, author: "Aesop", hasCover: true };
  const made = await parentAtBooks([covered]);
  await openBook();
  expect(main()).toContain(hint);

  press("Add to my books");
  await heading("Check your book");
  expect([valueOf("Title"), valueOf("Author (you can skip this)")]).toEqual([fox.title, "Aesop"]);
  expect(screen.getByRole("img", { name: "The cover of the book you chose" })).toBeDefined();
  press("Add book");

  await heading("Books");
  await waitFor(() => {
    expect(made.server.books).toHaveLength(2);
  });
  expect(made.server.books[1]).toMatchObject({ title: fox.title, hasCover: true });
  expect(button(theirs)).not.toBeNull();
  expect(main()).not.toContain("A book of");
  await openBook();
  press(`Start reading ${fox.title}`);
  expect(await heading("You are reading")).toBeDefined();
});

test("SCREEN-097 Back from the filled form leads to the book screen", async () => {
  await parentAtBooks();
  await openBook();
  press("Add to my books");
  await heading("Check your book");

  press("Back");

  expect(await heading(fox.title)).toBeDefined();
});

test("SCREEN-035 SCREEN-097 a book of another account without a bookmark has no action to start", async () => {
  await parentAtBooks();
  await openBook();

  expect(button(/^Start reading/)).toBeNull();
  expect(button("Add to my books")).not.toBeNull();
});

test("SCREEN-035 SCREEN-036 what the parent read there is shown, also while a retelling is awaited", async () => {
  const made = await readBeforeItWasTheirs("handIn");
  made.server.setRetellings("awaited");

  await openBook();

  expect(main()).toContain("Last time");
  expect(main()).toContain("You read for 20 minutes.");
  expect(button(/^Start reading/)).toBeNull();
});

test("SCREEN-035 the logic starts nothing in a book of another account", async () => {
  const made = await parentAtBooks();

  made.logic.bookmarks.start();
  made.logic.unfinished.ask();
  made.logic.unfinished.startAgain();
  await settled();

  expect(made.server.received).toEqual([]);
  expect(made.logic.reading.sessions.value).toEqual([]);
});

test("SCREEN-030 the unfinished reading session of such a book is gone on with, or discarded after a warning", async () => {
  const made = await readBeforeItWasTheirs("stop");
  await openUnfinished();
  expect(button("Go on")).not.toBeNull();
  expect(button("Read on")).not.toBeNull();
  expect(button("Start a new one")).toBeNull();

  press("Discard");
  press("Keep it");
  press("Discard");
  pressWithFocus(await screen.findByRole("button", { name: "Yes, discard it" }));

  await waitFor(() => {
    expect(screen.queryByRole("heading", { level: 2, name: "Go on reading?" })).toBeNull();
  });
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: fox.title }));
  expect(button(/^Start reading/)).toBeNull();
  expect(button("Go on")).toBeNull();
  expect(made.server.received.map(({ kind }) => kind)).toEqual(["start", "stop", "discard"]);
});

test("SCREEN-030 two of them, one that only the core server knows, are discarded together", async () => {
  const made = await readBeforeItWasTheirs("stop");
  // One from another device, started while the book was the parent's.
  made.server.giveBook(fox.id, parent);
  await made.server.startReadingSession("00000000-0000-4000-8000-0000000000e1", { bookId: fox.id, startedAt: started });
  made.server.giveBook(fox.id, bookworm);
  await openUnfinished();
  await waitFor(() => {
    expect(main()).toContain("You did not finish 2 reading sessions.");
  });
  expect(screen.getAllByRole("button", { name: "Go on" })).toHaveLength(2);

  press("Discard");
  press("Yes, discard them");

  await waitFor(() => {
    expect(screen.queryByRole("heading", { level: 2, name: "Go on reading?" })).toBeNull();
  });
  await settled();
  expect(made.server.received.filter(({ kind }) => kind === "discard")).toHaveLength(2);
  expect(made.server.received.filter(({ kind }) => kind === "start")).toHaveLength(2);
});

test("SCREEN-044 SCREEN-042 such a book offers no finish, also once handed in, and can be deleted", async () => {
  const made = await readBeforeItWasTheirs("handIn");

  await openBook();

  expect(button("I finished this book")).toBeNull();
  expect(button("Delete this book")).not.toBeNull();
  made.close();
});

test("SCREEN-044 the screen of a submitted reading session offers no finish in such a book", async () => {
  const made = await parentAtBooks([fox], ({ server }) => {
    server.giveBook(fox.id, parent);
  });
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.reading.markScanned(true);
  made.logic.reading.submit();
  await heading("Well done!");
  expect(button("I finished this book")).not.toBeNull();

  made.server.giveBook(fox.id, bookworm);
  made.close();
  await made.open();

  await heading("Well done!");
  await waitFor(() => {
    expect(button("I finished this book")).toBeNull();
  });
});

test.each(["start", "finish"] as const)(
  "DEVICE-007 a %s that the core server refuses as not one's own is told, and not repeated",
  async (kind) => {
    const made = await parentAtBooks([fox], ({ server }) => {
      server.giveBook(fox.id, parent);
    });
    let asked = 0;
    const { startReadingSession, finishBook } = made.server;
    made.server.startReadingSession = async (...args) => {
      asked += 1;
      return startReadingSession(...args);
    };
    made.server.finishBook = async (...args) => {
      asked += 1;
      return finishBook(...args);
    };
    made.server.goDown();
    if (kind === "start") {
      await startReading();
      made.clock.advance(20 * 60_000);
      press("Stop reading");
      await heading("Show your pages");
      made.logic.reading.markScanned(true);
      made.logic.reading.submit();
      await heading("Well done!");
      press("Done");
    } else {
      made.logic.reading.finishBook(fox.id);
    }
    await settled();
    made.server.giveBook(fox.id, bookworm);
    made.server.comeUp();
    asked = 0;

    await made.logic.wake();
    await settled();
    await made.logic.wake();
    await settled();

    expect(asked).toBe(1);
    const message = messages.value.rejectionBookNotOwned;
    await waitFor(() => {
      expect(document.body.textContent).toContain(message);
    });
    if (kind === "start") {
      press("Discard");
      press("Yes, discard it");
      await waitFor(() => {
        expect(document.body.textContent).not.toContain(message);
      });
    }
  },
);
