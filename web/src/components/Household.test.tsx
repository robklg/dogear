import { screen, waitFor } from "@testing-library/preact";
import { expect, test } from "vitest";

import type { Account } from "../logic";
import {
  bookworm,
  device,
  follow,
  fox,
  heading,
  openBook,
  press,
  pressWithFocus,
  said,
  startReading,
  stopReadingToHandIn,
} from "../test/app";
import { settled } from "../test/fakes";

const parent: Account = {
  ...bookworm,
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  goals: [],
};

/** A device on which a parent is signed in, in a household with bookworm, on the books screen. */
async function openAsParent() {
  const made = device([fox], parent);
  made.server.holdSignIn(bookworm);
  made.server.holdSignIn(parent);
  const app = await made.open();
  await heading("Books");
  return { ...made, ...app };
}

async function openSettings() {
  const made = await openAsParent();
  follow("The household");
  await heading("The household");
  follow(`${bookworm.name} Reader`);
  await heading(bookworm.name);
  follow("View or edit settings");
  await heading(`Settings of ${bookworm.name}`);
  return made;
}

function householdLink(): HTMLElement | null {
  return screen.queryByRole("link", { name: "The household" });
}

test("SCREEN-098 the app bar offers the household to a parent, and marks it on that screen", async () => {
  await openAsParent();
  expect(householdLink()?.getAttribute("aria-current")).toBeNull();

  follow("The household");
  await heading("The household");

  expect(householdLink()?.getAttribute("aria-current")).toBe("page");
});

test("SCREEN-098 a reader is not offered the household", async () => {
  const made = device([fox]);
  made.server.holdSignIn(bookworm);
  await made.open();
  await heading("Books");

  expect(householdLink()).toBeNull();
});

test("SCREEN-098 the household is offered before the sign-in is confirmed", async () => {
  const made = await openAsParent();
  made.close();
  made.server.goDown();

  await made.open();
  await heading("Books");

  expect(householdLink()).not.toBeNull();
});

test("SCREEN-098 the household is not offered while reading, nor on the screens after it", async () => {
  await openAsParent();
  await startReading();
  expect(householdLink()).toBeNull();

  await stopReadingToHandIn();

  expect(householdLink()).toBeNull();
});

test("SCREEN-034 the account screen of a parent sets their own languages and leads to no household", async () => {
  await openAsParent();

  follow("Your account");
  await heading("Your account");

  expect(screen.getByLabelText("Language of the app")).toBeDefined();
  expect(screen.getByRole("button", { name: "Remove French" })).toBeDefined();
  // The one way to the household is the app bar.
  expect(screen.getAllByRole("link", { name: "The household" })).toHaveLength(1);
});

test("SCREEN-010 SCREEN-035 SCREEN-044 a parent reads and finishes a book of their own as a reader does", async () => {
  await openAsParent();
  await openBook();

  expect(screen.getByRole("button", { name: `Start reading ${fox.title}` })).toBeDefined();
  expect(screen.getByRole("button", { name: "Delete this book" })).toBeDefined();
  press("I finished this book");

  await screen.findByRole("button", { name: "Yes, I finished it" });
});

test("SCREEN-098 the household is not offered while signed out", async () => {
  const made = await openAsParent();
  await made.logic.signOut.signOut();
  await settled();

  expect(householdLink()).toBeNull();
});

test("SCREEN-015 the screen of a reader has their name as the title and the way to their settings", async () => {
  await openAsParent();
  follow("The household");
  await heading("The household");

  follow(`${bookworm.name} Reader`);

  await heading(bookworm.name);
  expect(screen.getByRole("link", { name: "View or edit settings" }).getAttribute("href")).toBe(
    "/household/reader/settings",
  );
});

test("SCREEN-099 the languages of a reader show as text with a note, and no control for them", async () => {
  await openSettings();

  const main = screen.getByRole("main").textContent;
  expect(main).toContain("Bookworm can change these languages on their own account screen too.");
  // The note stands under the languages, before the birth date, with the text and with the editors.
  const expectNoteBetween = (): void => {
    const text = screen.getByRole("main").textContent;
    const note = text.indexOf("Bookworm can change these languages");
    expect(note).toBeGreaterThan(text.indexOf("Languages of the books of Bookworm"));
    expect(note).toBeLessThan(text.indexOf("Birth date"));
  };
  expectNoteBetween();
  press("Edit");
  await screen.findByLabelText("Add a language");
  expectNoteBetween();
  press("Done");
  await waitFor(() => {
    expect(screen.queryByLabelText("Add a language")).toBeNull();
  });
  expect(main).toContain("Same as this device");
  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["English", "French", "German"]);
  expect(screen.queryByLabelText("Language of the app")).toBeNull();
  expect(screen.queryByLabelText("Add a language")).toBeNull();
  expect(screen.queryByRole("button", { name: /^Remove / })).toBeNull();
  // The birth date needs no step.
  expect(screen.getByLabelText("Birth date")).toBeDefined();
});

test("SCREEN-099 Edit shows both editors and keeps the focus, and Done shows the new values", async () => {
  await openSettings();
  const button = screen.getByRole("button", { name: "Edit" });

  pressWithFocus(button);

  await screen.findByLabelText("Language of the app");
  expect(screen.getByLabelText("Add a language")).toBeDefined();
  expect(button.textContent).toBe("Done");
  expect(document.activeElement).toBe(button);

  press("Remove French");
  await waitFor(() => {
    expect(screen.queryByRole("button", { name: "Remove French" })).toBeNull();
  });
  press("Done");

  await waitFor(() => {
    expect(screen.queryByLabelText("Add a language")).toBeNull();
  });
  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["English", "German"]);
});

test("SCREEN-099 a change that is not stored shows its message and the value that holds stays", async () => {
  const made = await openSettings();
  press("Edit");
  await screen.findByLabelText("Add a language");
  made.server.goDown();

  press("Remove French");

  await waitFor(() => {
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  });
  expect(screen.getByRole("button", { name: "Remove French" })).toBeDefined();
});
