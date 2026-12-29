import { screen, waitFor, within } from "@testing-library/preact";
import { expect, test } from "vitest";

import type { Account } from "../logic";
import { bookworm, choose, device, follow, fox, heading, press, said, valueOf } from "../test/app";

const parent: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "Storyteller", role: "parent", goals: [] };

async function openAccount(account: Account): Promise<void> {
  const { server, open } = device([fox], account);
  server.holdSignIn(account);
  await open();
  await heading("Books");
  follow("Your account");
  await heading("Your account");
}

function controlsOfSettings(): HTMLElement[] {
  return [
    screen.getByRole("combobox", { name: "Language of the app" }),
    screen.getByRole("region", { name: "Languages of your books" }),
    screen.getByRole("combobox", { name: "Colours of the app" }),
    screen.getByRole("group", { name: "Your goals" }),
  ];
}

test.each([bookworm, parent])("SCREEN-050 the account screen of $name shows each setting, in order", async (account) => {
  await openAccount(account);

  const controls = controlsOfSettings();

  for (const [index, control] of controls.slice(1).entries()) {
    expect(controls[index]?.compareDocumentPosition(control)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  }
});

test("SCREEN-053 SCREEN-055 each skill is a goal to choose, and each theme a choice", async () => {
  await openAccount(bookworm);
  const goals = within(screen.getByRole("group", { name: "Your goals", description: "You can choose more than one." }));

  expect(goals.getAllByRole("checkbox")).toHaveLength(3);
  expect(goals.getByRole("checkbox", { name: "Understanding what I read", checked: true })).toBeDefined();
  expect(
    within(screen.getByRole("combobox", { name: "Colours of the app" }))
      .getAllByRole("option")
      .map((option) => option.textContent),
  ).toEqual(["Light or dark, as this device", "Light", "Dark"]);

  goals.getByRole("checkbox", { name: "Reading faster" }).click();

  await waitFor(() => {
    expect(goals.getByRole("checkbox", { name: "Reading faster", checked: true })).toBeDefined();
  });
});

test("SCREEN-084 the account screen leads to the themes from the setting of the theme, also with a balance of zero", async () => {
  await openAccount(bookworm);

  const link = screen.getByRole("link", { name: "Get more colours" });
  expect(screen.getByRole("combobox", { name: "Colours of the app" }).compareDocumentPosition(link)).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  follow("Get more colours");

  await heading("Colours");
  await waitFor(() => {
    // The sentence also holds for a reader who spent everything.
    expect(screen.getByRole("main").textContent).toContain("You have no dog-ears.");
  });
});

test("SCREEN-084 the account screen has no way to the themes while the onboarding is open", async () => {
  const newcomer: Account = { ...bookworm, goals: [] };
  const { server, open } = device([fox], newcomer);
  server.holdSignIn(newcomer);
  await open();
  await heading("Which language should the app speak?");

  follow("Your account");
  await heading("Your account");

  expect(screen.queryByRole("link", { name: "Get more colours" })).toBeNull();
});

test("SCREEN-055 the setting offers a bought theme", async () => {
  const { server, open } = device([fox]);
  server.holdSignIn(bookworm);
  server.giveTheme(bookworm, "meadow");
  await open();
  await heading("Books");

  follow("Your account");
  await heading("Your account");

  await screen.findByRole("option", { name: "Meadow" });
  choose("Colours of the app", "Meadow");
  await waitFor(() => {
    expect(valueOf("Colours of the app")).toBe("meadow");
  });
});

test("SCREEN-053 the last goal stays chosen, and the screen says why", async () => {
  await openAccount(bookworm);

  screen.getByRole("checkbox", { name: "Understanding what I read" }).click();

  await waitFor(() => {
    expect(said().alerts).toEqual(["Choose at least one."]);
  });
  expect(screen.getByRole("checkbox", { name: "Understanding what I read", checked: true })).toBeDefined();
});

test("SCREEN-050 the settings screen of a reader shows no goals and no theme", async () => {
  const { server, open } = device([fox], parent);
  server.holdSignIn(bookworm);
  server.holdSignIn(parent);
  const { logic } = await open();
  await heading("Books");

  logic.navigation.open("household");
  await heading("The household");
  follow("Bookworm Reader");
  await heading("Bookworm");
  follow("View or edit settings");
  await heading("Settings of Bookworm");
  press("Edit");

  expect(screen.queryByRole("group", { name: "Your goals" })).toBeNull();
  expect(screen.queryByRole("combobox", { name: "Colours of the app" })).toBeNull();
});
