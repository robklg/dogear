import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import { deviceOfBookworm, enter, follow, heading, openFindBook, press, said, submitIsHandled, valueOf } from "../test/app";

const searchLabel = "Which book are you reading?";

/** The addresses of the pictures in the part of the page that has this name. */
function covers(region: HTMLElement = document.body): (string | null)[] {
  return Array.from(region.querySelectorAll("img")).map((image) => image.getAttribute("src"));
}

async function findFoxes(): Promise<void> {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "fox");
  press("Find book");
  await screen.findByRole("button", { name: "Choose The Fox and the Crow by Aesop" });
}

test("the screen has a way back, one field with its hint, and a link to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();

  expect(screen.getByRole("button", { name: "Back" })).toBeDefined();
  expect(
    screen.getByRole("textbox", {
      name: searchLabel,
      description: "Type the title of the book, or its ISBN number.",
    }),
  ).toBeDefined();
  expect(screen.getByRole("link", { name: "Type it in yourself" }).getAttribute("href")).toBe("/books/new");
  expect(screen.queryByLabelText("Title")).toBeNull();
  expect(submitIsHandled("Find your book")).toBe(true);
});

test("a reader who types the book in goes to the form", async () => {
  await deviceOfBookworm();
  await openFindBook();

  follow("Type it in yourself");

  expect(await heading("Check your book")).toBeDefined();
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

test("a search without a match tells the reader to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "a book that nobody wrote");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(['The app found no such book. Choose "Type it in yourself" and fill in what you know.']);
  });
});

test("an outage of the catalogue tells the reader to type the book in", async () => {
  await deviceOfBookworm();
  await openFindBook();
  enter(searchLabel, "outage");

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(['The app cannot find books right now. Choose "Type it in yourself".']);
  });
});

test("a search that the core server does not answer says so and keeps the text", async () => {
  const { server } = await deviceOfBookworm();
  await openFindBook();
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
  await openFindBook();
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
  await openFindBook();

  press("Find book");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Type the title of the book, or its ISBN number."]);
  });
});
