import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import {
  bookworm,
  device,
  deviceOfBookworm,
  enter,
  follow,
  heading,
  openCheckBook,
  openFindBook,
  press,
  said,
  signInAsBookworm,
  valueOf,
} from "../test/app";

const searchLabel = "Which book are you reading?";
const pageCountLabel = "Number of pages (you can skip this)";

test("SCREEN-009 a reader who goes back finds the search and its candidates, and the form with its values", async () => {
  const { history } = await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
  press("Choose The Fox and the Crow by Aesop");
  await heading("Check your book");
  enter("Title", "The Fox and the Crow, retold");
  enter(pageCountLabel, "50");

  press("Back");
  await heading("Find your book");

  expect(valueOf(searchLabel)).toBe("fox");
  expect(screen.getByRole("list", { name: "Books that the app found" })).toBeDefined();

  // The browser's own Back and forward do the same.
  history.go(1);
  expect(await heading("Check your book")).toBeDefined();
  expect([valueOf("Title"), valueOf(pageCountLabel)]).toEqual(["The Fox and the Crow, retold", "50"]);
});

test("SCREEN-009 the form keeps what a reader typed when the reader goes back and types the book in again", async () => {
  await deviceOfBookworm();
  await openCheckBook();
  enter("Title", "The Tortoise and the Hare");

  press("Back");
  await heading("Find your book");
  follow("Type it in yourself");

  expect(await heading("Check your book")).toBeDefined();
  expect(valueOf("Title")).toBe("The Tortoise and the Hare");
});

test("what a screen said goes when the reader leaves it", async () => {
  await deviceOfBookworm();
  await openFindBook();
  press("Find book");
  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book, or its ISBN number."]);
  });

  press("Back");
  await heading("Books");
  await openFindBook();

  expect(said().alerts).toEqual([]);
});

test("a page opened on the form shows it, and Back goes to the screen before it, twice", async () => {
  const { server, history, open } = device();
  server.holdSignIn(bookworm);
  history.visit("/books/new");
  await open();
  await heading("Check your book");

  press("Back");
  await heading("Find your book");
  press("Back");
  await heading("Books");

  expect(history.entry().path).toBe("/");
});

test("a page opened on the account shows it after the reader signs in", async () => {
  const made = device();
  made.history.visit("/account");
  await made.open();

  expect(await heading("Sign in")).toBeDefined();
  signInAsBookworm();

  expect(await heading("Your account")).toBeDefined();
});

test("a reading session takes the screen from the path, and Done returns to the books", async () => {
  const { history, logic } = await deviceOfBookworm();
  follow("Your account");
  await heading("Your account");

  logic.reading.start(logic.books.list.value[0]?.id ?? "");

  expect(await heading("You are reading")).toBeDefined();
  press("Stop reading");
  await heading("What did you read?");
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");

  press("Done");

  expect(await heading("Books")).toBeDefined();
  expect(history.current()).toBe(0);
});

test("the account screen has a way back, the greeting and the way to sign out", async () => {
  await deviceOfBookworm();

  follow("Your account");

  expect(await heading("Your account")).toBeDefined();
  expect(screen.getByRole("main").textContent).toContain("Hello, Bookworm!");
  expect(screen.getByRole("button", { name: "Back" })).toBeDefined();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign out" })?.className).toBe("quiet");
  press("Back");
  expect(await heading("Books")).toBeDefined();
});

test("the books have no way back, and the app bar has no greeting and no way to sign out", async () => {
  await deviceOfBookworm();

  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  expect(screen.getByRole("banner").textContent).toBe("DogearB");
  expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
});

test("after a book is added, the browser's Back and forward do not show the filled form again", async () => {
  const { history } = await deviceOfBookworm();
  await openCheckBook();
  enter("Title", "The Tortoise and the Hare");
  press("Add book");
  await screen.findByRole("button", { name: "Start reading The Tortoise and the Hare" });

  history.go(1);
  await heading("Find your book");
  history.go(1);
  await heading("Check your book");

  expect(valueOf("Title")).toBe("");
  expect(said().statuses).toEqual([]);
});

test("the app bar offers the account on the books and not while a reading session takes the screen", async () => {
  await deviceOfBookworm();
  expect(screen.getByRole("link", { name: "Your account" })).toBeDefined();

  press("Start reading The Fox and the Crow");
  await heading("You are reading");
  expect(screen.queryByRole("link", { name: "Your account" })).toBeNull();
  press("Stop reading");
  await heading("What did you read?");

  expect(screen.queryByRole("link", { name: "Your account" })).toBeNull();
});
