import { act, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import type { Account } from "../logic";
import { fill, locale } from "../messages";
import { en } from "../messages/en";
import { nl } from "../messages/nl";
import { bookworm, device, follow, fox, heading } from "../test/app";

const parent: Account = {
  ...bookworm,
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
  goals: [],
};

async function openAccount(account: Account): Promise<void> {
  const { server, open } = device([fox], account);
  server.holdSignIn(account);
  await open();
  await heading("Books");
  follow("Your account");
  await heading("Your account");
}

const main = (): string => screen.getByRole("main").textContent;

test.each([bookworm, parent])("SCREEN-094 $name is told for how many days photos are kept, and why", async (account) => {
  await openAccount({ ...account, photosKeptDays: 7 });

  expect(main()).toContain(fill(en.photosKept, { count: "7" }));
  expect(main()).toContain("for 7 days");
  expect(main()).toContain("find out what went wrong");
});

test("SCREEN-094 one day is told as one day", async () => {
  await openAccount({ ...bookworm, photosKeptDays: 1 });

  expect(main()).toContain("for 1 day,");
});

test("SCREEN-094 nothing is said where the core server keeps no photo", async () => {
  await openAccount(bookworm);

  expect(main()).not.toContain("keeps your photos");
});

test("SCREEN-094 the note is told in the language of the app", async () => {
  await openAccount({ ...bookworm, photosKeptDays: 7 });

  // As the start of the app does for an account with the app in Dutch.
  await act(() => {
    locale.value = "nl";
  });

  expect(main()).toContain(fill(nl.photosKept, { count: "7" }));
});
