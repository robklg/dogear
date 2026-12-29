import { fireEvent, render, screen, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import { createLogic, type Account } from "../logic";
import { knownLanguage } from "../mock/language";
import { choose, follow, heading, press } from "../test/app";
import {
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels, fakeCovers, fakeCoverStore, fakePhotoScaler, fakePhotoStore,
  fakeHistory,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  settled,
} from "../test/fakes";
import { App } from "./App";

const dutch = knownLanguage("nl");
const english = knownLanguage("en");
const german = knownLanguage("de");

const parent: Account = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  bookLanguages: [english, german],
  tier: "navigator",
  goals: [],
};
const child: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Bookworm",
  role: "reader",
  bookLanguages: [english],
  tier: "navigator",
  goals: ["comprehension"],
};
const sibling: Account = {
  id: "00000000-0000-4000-8000-00000000000b",
  name: "Alice",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};

/** The app open on a household of a parent and two readers, with the named account signed in. */
async function openAs(account: Account, path = "/account"): Promise<void> {
  const server = fakeCoreServer([parent, child, sibling]);
  server.holdSignIn(account);
  const history = fakeHistory(path);
  const logic = createLogic({
    api: server,
    covers: fakeCovers,
        photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    storage: fakeStorage(),
    history,
    clock: fakeClock(),
    scheduler: fakeScheduler(),
    newId: fakeUuidSource(),
    bookLanguage: english,
    reload: () => undefined,
  });
  history.onMove(logic.navigation.follow);
  render(<App logic={logic} />);
  await logic.wake();
  await settled();
}

function listed(region: HTMLElement): (string | null)[] {
  return within(region).getAllByRole("listitem").map((item) => item.firstChild?.textContent ?? null);
}

test("SCREEN-012 the account screen lists the book languages by name", async () => {
  await openAs(parent);
  await heading("Your account");

  const region = screen.getByRole("region", { name: "Languages of your books" });
  expect(listed(region)).toEqual(["English", "German"]);
});

test("SCREEN-012 the add select leaves out the languages that the list holds", async () => {
  await openAs(parent);
  await heading("Your account");

  const options = within(screen.getByLabelText("Add a language")).getAllByRole("option").map((option) => option.textContent);
  expect(options).not.toContain("English");
  expect(options).not.toContain("German");
  expect(options).toContain("Dutch");
  expect(options).toContain("Western Frisian");
});

test("SCREEN-012 a language is added and shown at once", async () => {
  await openAs(parent);
  await heading("Your account");

  choose("Add a language", "Dutch");

  await screen.findByRole("button", { name: "Remove Dutch" });
  const region = screen.getByRole("region", { name: "Languages of your books" });
  expect(listed(region)).toEqual(["English", "German", "Dutch"]);
});

test("SCREEN-012 a language is removed, and the only language has no remove button", async () => {
  await openAs(parent);
  await heading("Your account");

  press("Remove German");

  await screen.findByRole("region", { name: "Languages of your books" });
  await settled();
  expect(screen.queryByRole("button", { name: "Remove German" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Remove English" })).toBeNull();
});

test("SCREEN-014 an account without book languages shows the language of the app", async () => {
  await openAs(sibling);
  await heading("Your account");

  const region = screen.getByRole("region", { name: "Languages of your books" });
  expect(listed(region)).toEqual(["English"]);
});

test("SCREEN-015 the household screen lists each account by name and role, and only a reader can be opened", async () => {
  await openAs(parent, "/household");
  await heading("The household");

  const rows = await screen.findAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual(["Alice Reader", "Bookworm Reader", "Storyteller Parent"]);
  expect(within(screen.getByRole("main")).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
    "/household/reader",
    "/household/reader",
  ]);
  expect(screen.queryByLabelText("Language of the app")).toBeNull();
  expect(screen.queryByRole("region", { name: /Languages of the books/ })).toBeNull();
});

test("SCREEN-099 SCREEN-012 the parent changes the languages of a reader after Edit", async () => {
  await openAs(parent, "/household");
  await heading("The household");

  follow("Alice Reader");
  await heading("Alice");
  follow("View or edit settings");
  await heading("Settings of Alice");
  press("Edit");

  const region = screen.getByRole("region", { name: "Languages of the books of Alice" });
  fireEvent.change(within(region).getByLabelText("Add a language"), { target: { value: dutch } });
  await within(region).findByRole("button", { name: "Remove Dutch" });
  expect(listed(region)).toEqual(["English", "Dutch"]);
});

test("SCREEN-015 a reader who opens the household path sees the books screen", async () => {
  await openAs(child, "/household");

  await heading("Books");
});
