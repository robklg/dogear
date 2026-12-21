import { fireEvent, screen, waitFor } from "@testing-library/preact";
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

const searchLabel = "Which book are you reading?";
const authorLabel = "Author (you can skip this)";

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

async function findFoxes(): Promise<void> {
  await deviceOfBookworm();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
}

test("the form to find a book is above the form to add one, and does not take the label of the title", async () => {
  await deviceOfBookworm();

  const find = screen.getByRole("form", { name: "Find a book" });
  const add = screen.getByRole("form", { name: "Add a book" });

  expect(find.compareDocumentPosition(add) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getAllByLabelText("Title")).toHaveLength(1);
  expect(
    screen.getByRole("textbox", {
      name: searchLabel,
      description: "Type the title of the book, or its ISBN number.",
    }),
  ).toBeDefined();
  expect(submitIsHandled("Find a book")).toBe(true);
});

test("SCREEN-006 a reader finds a book and sees its candidates with their covers, titles and authors", async () => {
  await findFoxes();

  const candidates = screen.getByRole("list", { name: "Books that the app found" });
  expect(candidates.textContent).toBe(
    "The Fox and the CrowAesopChooseThe Fox and the CrowJean de La FontaineChoose",
  );
  expect(covers(candidates)).toEqual(["/api/catalogue-covers/8461797"]);
  expect(screen.getByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" })).toBeDefined();
});

test("SCREEN-006 a reader chooses a candidate, the form is filled in and the focus goes to the form", async () => {
  await findFoxes();

  press("Choose The Fox and the Crow by Aesop");

  expect(bookForm()).toEqual(["The Fox and the Crow", "en", "48"]);
  expect(valueOf(authorLabel)).toBe("Aesop");
  expect(screen.queryByRole("list", { name: "Books that the app found" })).toBeNull();
  expect(screen.queryByRole("button", { name: /^Choose/ })).toBeNull();
  expect(said().statuses).toEqual(["The form is filled in. Check if it is right."]);
  expect(document.activeElement).toBe(screen.getByLabelText("Title"));
  expect(covers(screen.getByRole("form", { name: "Add a book" }))).toEqual(["/api/catalogue-covers/8461797"]);
  expect(screen.getByRole("button", { name: "Leave out the cover" })).toBeDefined();
});

test("SCREEN-006 what the catalogue does not know stays in the form, and every value can be changed", async () => {
  await deviceOfBookworm();
  enter(pageCountLabel, "99");
  choose("Language", "German");
  enter(searchLabel, "fox");
  press("Find book");

  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Jean de La Fontaine" });
  press("Choose The Fox and the Crow by Jean de La Fontaine");

  expect(bookForm()).toEqual(["The Fox and the Crow", "fr", "99"]);
  expect(screen.queryByRole("button", { name: "Leave out the cover" })).toBeNull();
  enter("Title", "The Tortoise and the Hare");
  enter(authorLabel, "Someone else");
  choose("Language", "English");
  enter(pageCountLabel, "32");
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "en", "32"]);
  expect(valueOf(authorLabel)).toBe("Someone else");
});

test("SCREEN-006 a reader chooses among the page counts of the editions, or types one", async () => {
  await findFoxes();
  press("Choose The Fox and the Crow by Aesop");

  const choices = screen.getByRole("group", { name: "Not every printing has the same number of pages. Choose a number if it is right for your book, or type your own." });
  // A sighted reader needs the reason for the numbers as much.
  expect(choices.textContent).toContain("Choose a number if it is right for your book");
  expect(Array.from(choices.querySelectorAll("button")).map((button) => button.textContent)).toEqual(["48", "52"]);
  press("Use 52 pages");
  expect(valueOf(pageCountLabel)).toBe("52");
  enter(pageCountLabel, "50");
  expect(valueOf(pageCountLabel)).toBe("50");
  expect(screen.getByRole("button", { name: "Use 48 pages" })).toBeDefined();
});

test("a candidate without other page counts offers no choice among them", async () => {
  await deviceOfBookworm();
  enter(searchLabel, "hare");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Tortoise and the Hare by Aesop" });
  press("Choose The Tortoise and the Hare by Aesop");

  expect(screen.queryByRole("group", { name: "Not every printing has the same number of pages. Choose a number if it is right for your book, or type your own." })).toBeNull();
  expect(valueOf(pageCountLabel)).toBe("32");
});

test("SCREEN-006 a book is added with the cover of its candidate, and the list shows the cover", async () => {
  const { server } = await deviceOfBookworm();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  press("Choose The Fox and the Crow by Aesop");

  press("Add book");

  expect(await screen.findByRole("button", { name: "Start reading The Fox and the Crow" })).toBeDefined();
  await waitFor(() => {
    expect(server.books).toHaveLength(2);
  });
  expect(server.books[1]).toMatchObject({ author: "Aesop", pageCount: 48, hasCover: true });
  expect(screen.getAllByRole("listitem").flatMap((item) => covers(item))).toEqual([
    `/api/books/${fakeBookId(2)}/cover`,
  ]);
  expect(bookForm()).toEqual(["", "en", ""]);
  expect(valueOf(authorLabel)).toBe("");
  expect(valueOf(searchLabel)).toBe("");
  expect(screen.queryByRole("button", { name: "Leave out the cover" })).toBeNull();
});

test("a reader who leaves the cover out adds the book without it", async () => {
  const { server } = await deviceOfBookworm();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  press("Choose The Fox and the Crow by Aesop");

  press("Leave out the cover");
  expect(covers(screen.getByRole("form", { name: "Add a book" }))).toEqual([]);
  press("Add book");

  await waitFor(() => {
    expect(server.books).toHaveLength(2);
  });
  expect(server.books[1]).toMatchObject({ hasCover: false });
});

test("a search without a match tells the reader to add the book below", async () => {
  await deviceOfBookworm();
  enter(searchLabel, "a book that nobody wrote");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app found no such book. Add the book below, with what you know about it."]);
  });
});

test("an outage of the catalogue tells the reader to add the book below", async () => {
  await deviceOfBookworm();
  enter(searchLabel, "outage");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot find books right now. Add the book below yourself."]);
  });
});

test("a search that the core server does not answer says so and keeps the text", async () => {
  const { server } = await deviceOfBookworm();
  enter(searchLabel, "fox");
  server.goDown();

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect(valueOf(searchLabel)).toBe("fox");
  expect(server.searches).toEqual([]);
});

test("a search says on its button that it waits for its answer, and that the button is not available", async () => {
  const { server } = await deviceOfBookworm();
  enter(searchLabel, "fox");
  expect(screen.getByRole("button", { name: "Find book" }).getAttribute("aria-disabled")).toBe("false");
  server.pause();

  press("Find book");

  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Finding the book…" }).getAttribute("aria-disabled")).toBe("true");
  });
  server.resume();
  expect(await screen.findByRole("button", { name: "Find book" })).toBeDefined();
});

test("a blank search is told with the message of the core server", async () => {
  await deviceOfBookworm();

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book, or its ISBN number."]);
  });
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

test("a cover that did not load does not hide the cover of the next candidate", async () => {
  await findFoxes();
  press("Choose The Fox and the Crow by Aesop");
  const form = screen.getByRole("form", { name: "Add a book" });
  fireEvent.error(form.querySelector("img") as Element);
  enter(searchLabel, "hare");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Tortoise and the Hare by Aesop" });

  press("Choose The Tortoise and the Hare by Aesop");

  expect(covers(form)).toEqual(["/api/catalogue-covers/2514003"]);
  expect(form.querySelector("img")?.hidden).toBe(false);
});
