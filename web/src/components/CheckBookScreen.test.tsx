import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  choose,
  deviceOfBookworm,
  enter,
  fox,
  heading,
  openCheckBook,
  openFindBook,
  press,
  said,
  submitIsHandled,
  valueOf,
} from "../test/app";
import { fakeBookId, settled } from "../test/fakes";

const pageCountLabel = "Number of pages (you can skip this)";
const searchLabel = "Which book are you reading?";
const authorLabel = "Author (you can skip this)";

function bookForm(): string[] {
  return [valueOf("Title"), valueOf("Language"), valueOf(pageCountLabel)];
}

function fillBookForm(): void {
  enter("Title", "The Tortoise and the Hare");
  choose("Language", "French");
  enter(pageCountLabel, "32");
}

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

/** Find books for a search, as a reader does on the screen that finds a book. */
async function find(text: string, candidate: string): Promise<void> {
  await openFindBook();
  enter(searchLabel, text);
  press("Find book");
  await screen.findByRole("button", { name: candidate });
}

async function findFoxes(): Promise<void> {
  await deviceOfBookworm();
  await find("fox", "Choose The Fox and the Crow by Aesop");
}

test("the form offers its languages by name, and starts in the language of the locale", async () => {
  await deviceOfBookworm();
  await openCheckBook();

  expect(screen.getByRole("form", { name: "Check your book" })).toBeDefined();
  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual([
    "Dutch",
    "English",
    "French",
    "German",
  ]);
  expect(bookForm()).toEqual(["", "en", ""]);
  expect(screen.getAllByLabelText("Title")).toHaveLength(1);
});

test("SCREEN-005 a book that the core server does not answer stays in the form, with a message", async () => {
  const { server } = await deviceOfBookworm();
  await openCheckBook();
  fillBookForm();
  server.goDown();

  press("Add book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "fr", "32"]);
  expect(screen.getByRole("heading", { level: 1, name: "Check your book" })).toBeDefined();

  server.comeUp();
  press("Add book");
  expect(await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(server.books).toHaveLength(2);
});

test("a page count that is no whole number is told, and the book is not sent", async () => {
  const { server } = await deviceOfBookworm();
  await openCheckBook();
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

test("the form says on its button that it waits for its answer, and that the button is not available", async () => {
  const { server } = await deviceOfBookworm();
  await openCheckBook();
  expect(screen.getByRole("button", { name: "Add book" }).getAttribute("aria-disabled")).toBe("false");
  fillBookForm();
  server.pause();

  press("Add book");

  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Adding the book…" }).getAttribute("aria-disabled")).toBe("true");
  });
  server.resume();
  expect(await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" })).toBeDefined();
  expect(server.books).toHaveLength(2);
});

test("the app handles the form, so the browser does not send it and load the page again", async () => {
  await deviceOfBookworm();
  await openCheckBook();

  expect(submitIsHandled("Check your book")).toBe(true);
});

test("the form and the focus stay while the core server confirms the same account once more", async () => {
  const { server, logic } = await deviceOfBookworm();
  await openCheckBook();
  const title = screen.getByLabelText("Title");
  title.focus();
  fillBookForm();
  server.pause();

  // The page returns from the back/forward cache.
  const confirmed = logic.storageChanged(null);
  await settled();
  expect(await heading("Check your book")).toBeDefined();
  server.resume();
  await confirmed;
  await settled();

  expect(await heading("Check your book")).toBeDefined();
  expect(document.activeElement).toBe(title);
  expect(bookForm()).toEqual(["The Tortoise and the Hare", "fr", "32"]);
});

test("a book that the core server rejects is told with the message of the code", async () => {
  const { server } = await deviceOfBookworm();
  await openCheckBook();
  server.rejectNextBook("book_title_blank");

  press("Add book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book."]);
  });
});

test("SCREEN-006 a reader chooses a candidate, the form is filled in and the focus goes to the heading", async () => {
  await findFoxes();

  press("Choose The Fox and the Crow by Aesop");

  expect(await heading("Check your book")).toBeDefined();
  expect(bookForm()).toEqual(["The Fox and the Crow", "en", "48"]);
  expect(valueOf(authorLabel)).toBe("Aesop");
  expect(screen.queryByRole("button", { name: /^Choose/ })).toBeNull();
  expect(said().statuses).toEqual(["The form is filled in. Check if it is right."]);
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
  expect(covers(screen.getByRole("form", { name: "Check your book" }))).toEqual(["/api/catalogue-covers/8461797"]);
  expect(screen.getByRole("button", { name: "Leave out the cover" })).toBeDefined();
});

test("SCREEN-006 what the catalogue does not know stays in the form, and every value can be changed", async () => {
  await deviceOfBookworm();
  await openCheckBook();
  enter(pageCountLabel, "99");
  choose("Language", "German");
  press("Back");
  await heading("Find your book");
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

  const choices = screen.getByRole("group", {
    name: "Not every printing has the same number of pages. Choose a number if it is right for your book, or type your own.",
  });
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
  await find("hare", "Choose The Tortoise and the Hare by Aesop");
  press("Choose The Tortoise and the Hare by Aesop");

  expect(
    screen.queryByRole("group", {
      name: "Not every printing has the same number of pages. Choose a number if it is right for your book, or type your own.",
    }),
  ).toBeNull();
  expect(valueOf(pageCountLabel)).toBe("32");
});

test("SCREEN-006 a book is added with the cover of its candidate, and the list shows the cover", async () => {
  const { server } = await deviceOfBookworm();
  await find("fox", "Choose The Fox and the Crow by Aesop");
  press("Choose The Fox and the Crow by Aesop");

  press("Add book");

  await heading("Books");
  await waitFor(() => {
    expect(screen.getAllByRole("button", { name: "Start reading The Fox and the Crow" })).toHaveLength(1);
  });
  expect(screen.getByRole("button", { name: "Choose The Fox and the Crow" })).toBeDefined();
  expect(server.books[1]).toMatchObject({ author: "Aesop", pageCount: 48, hasCover: true });
  // The book that was added last is the large one, and its picture is the only one on the screen.
  expect(covers()).toEqual([`/api/books/${fakeBookId(2)}/cover`]);
  expect(document.querySelector(".current-book img")?.getAttribute("src")).toBe(`/api/books/${fakeBookId(2)}/cover`);
  await openFindBook();
  expect(valueOf(searchLabel)).toBe("");
  press("Back");
  await heading("Books");
  await openCheckBook();
  expect(bookForm()).toEqual(["", "en", ""]);
  expect(valueOf(authorLabel)).toBe("");
  expect(screen.queryByRole("button", { name: "Leave out the cover" })).toBeNull();
});

test("a reader who leaves the cover out adds the book without it", async () => {
  const { server } = await deviceOfBookworm();
  await find("fox", "Choose The Fox and the Crow by Aesop");
  press("Choose The Fox and the Crow by Aesop");

  press("Leave out the cover");
  expect(covers(screen.getByRole("form", { name: "Check your book" }))).toEqual([]);
  press("Add book");

  await waitFor(() => {
    expect(server.books).toHaveLength(2);
  });
  expect(server.books[1]).toMatchObject({ hasCover: false });
});

test("a cover that did not load does not hide the cover of the next candidate", async () => {
  await findFoxes();
  press("Choose The Fox and the Crow by Aesop");
  const form = screen.getByRole("form", { name: "Check your book" });
  fireEvent.error(form.querySelector("img") as Element);
  press("Back");
  await heading("Find your book");
  enter(searchLabel, "hare");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Tortoise and the Hare by Aesop" });

  press("Choose The Tortoise and the Hare by Aesop");

  await heading("Check your book");
  const next = screen.getByRole("form", { name: "Check your book" });
  expect(covers(next)).toEqual(["/api/catalogue-covers/2514003"]);
  expect(next.querySelector("img")?.hidden).toBe(false);
});
