import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeCoreServer, type FakeCoreServer } from "../test/fakes";
import type { Account, AccountApi } from "./ports";
import { createThemeEditor, type ThemeEditor } from "./theme-editor";
import type { Theme } from "./themes";

const reader: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "reader",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: [],
};

function device(theme: string | null = null): {
  readonly server: FakeCoreServer;
  readonly editor: ThemeEditor;
  readonly sent: (string | null)[];
} {
  const server = fakeCoreServer([reader]);
  server.holdSignIn(reader);
  const sent: (string | null)[] = [];
  const api: Pick<AccountApi, "setTheme"> = {
    setTheme: async (chosen) => {
      sent.push(chosen);
      return server.setTheme(chosen);
    },
  };
  const held = signal<string | null>(theme);
  const editor = createThemeEditor({
    api,
    accountId: () => reader.id,
    held,
    onConfirmed: (changed) => {
      held.value = changed.theme ?? null;
    },
    onNotSignedIn: () => undefined,
  });
  return { server, editor, sent };
}

test("SCREEN-055 a reader chooses light, dark and the theme of the device again", async () => {
  const { editor, sent } = device();
  expect(editor.chosen.value).toBe("");

  await editor.choose("light");
  expect(editor.chosen.value).toBe("light");
  await editor.choose("dark");
  expect(editor.chosen.value).toBe("dark");
  await editor.choose("");
  expect(editor.chosen.value).toBe("");

  expect(sent).toEqual(["light", "dark", null]);
});

test("SCREEN-055 the choice that holds is not sent again", async () => {
  const { editor, sent } = device("dark");

  await editor.choose("dark");

  expect(sent).toEqual([]);
});

test("SCREEN-055 a choice that is not saved keeps the earlier one, and the editor says why", async () => {
  const { editor, server } = device("dark");
  server.goDown();

  await editor.choose("light");

  expect(editor.chosen.value).toBe("dark");
  expect(editor.failure.value).toBe("tryAgainLater");
});

test("SCREEN-055 a theme that the app does not know shows as that of the device", () => {
  expect(device("sepia").editor.chosen.value).toBe("");
});

/** An editor of an account that the device knows to own these further themes. */
function owning(owned: readonly Theme[], theme: string | null = null): ThemeEditor {
  return createThemeEditor({
    api: fakeCoreServer([reader]),
    accountId: () => reader.id,
    held: signal(theme),
    owned: signal(owned),
    onConfirmed: () => undefined,
    onNotSignedIn: () => undefined,
  });
}

test("SCREEN-055 without a known list the choices are light and dark", () => {
  expect(device().editor.options.value).toEqual(["light", "dark"]);
});

test("SCREEN-055 each owned theme is a choice, in the order of the list", () => {
  expect(owning(["campfire", "meadow"]).options.value).toEqual(["light", "dark", "meadow", "campfire"]);
});

test("SCREEN-055 the chosen theme is a choice also where it is not known as owned", () => {
  expect(owning([], "strawberry").options.value).toEqual(["light", "dark", "strawberry"]);
});

test("SCREEN-055 a theme that is not owned keeps the earlier choice, and the editor says why", async () => {
  const { editor } = device("dark");

  await editor.choose("meadow");

  expect(editor.chosen.value).toBe("dark");
  expect(editor.failure.value).toBe("rejectionThemeNotOwned");
});
