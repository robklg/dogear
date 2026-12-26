import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeCoreServer, settled, type FakeCoreServer } from "../test/fakes";
import { appLanguageChoices, createAppLanguageEditor, type AppLanguageEditor } from "./app-language";
import type { LanguageCode } from "./languages";
import type { Account } from "./ports";

const dutch = knownLanguage("nl");
const reader: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "reader",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: [],
};

interface Device {
  readonly server: FakeCoreServer;
  readonly editor: AppLanguageEditor;
  readonly confirmed: Account[];
  readonly signInAs: (id: string | null) => void;
  readonly expired: () => number;
}

function device(accounts: readonly Account[] = [reader]): Device {
  const server = fakeCoreServer(accounts);
  server.holdSignIn(reader);
  const held = signal<LanguageCode | null>(null);
  const confirmed: Account[] = [];
  let signedIn: string | null = reader.id;
  let expired = 0;
  const editor = createAppLanguageEditor({
    api: server,
    accountId: () => signedIn,
    held,
    onConfirmed: (account) => {
      held.value = account.appLanguage ?? null;
      confirmed.push(account);
    },
    onNotSignedIn: () => {
      expired += 1;
    },
  });
  return {
    server,
    editor,
    confirmed,
    signInAs: (id) => {
      signedIn = id;
    },
    expired: () => expired,
  };
}

test("SCREEN-034 the choices are the languages of the app, each in its own name", () => {
  expect(appLanguageChoices).toEqual([
    { value: "en", name: "English" },
    { value: "nl", name: "Nederlands" },
  ]);
});

test("SCREEN-034 a choice is stored, and the choice of the device clears it", async () => {
  const { editor, confirmed } = device();
  expect(editor.chosen.value).toBe("");

  await editor.choose("nl");
  expect(editor.chosen.value).toBe("nl");

  await editor.choose("");
  expect(editor.chosen.value).toBe("");
  expect(confirmed.map((account) => account.appLanguage)).toEqual([dutch, undefined]);
});

test("SCREEN-034 the choice that holds is not sent again", async () => {
  const { editor, confirmed } = device();

  await editor.choose("");

  expect(confirmed).toEqual([]);
});

test("SCREEN-034 a language that the app has no text for shows as the choice of the device", () => {
  const editor = createAppLanguageEditor({
    api: fakeCoreServer([reader]),
    accountId: () => reader.id,
    held: signal(knownLanguage("fr")),
    onConfirmed: () => undefined,
    onNotSignedIn: () => undefined,
  });

  expect(editor.chosen.value).toBe("");
});

test.each<[string, (made: Device) => void, string]>([
  [
    "a refusal",
    (made) => {
      made.server.rejectNextAppLanguage("account_not_found");
    },
    "rejectionAccountNotFound",
  ],
  [
    "an outage",
    (made) => {
      made.server.goDown();
    },
    "tryAgainLater",
  ],
  [
    "a sign-in that is not confirmed",
    (made) => {
      made.signInAs(null);
    },
    "tryAgainLater",
  ],
])("SCREEN-034 after %s the choice stays, and the editor says why", async (_case, prepare, message) => {
  const made = device();
  prepare(made);

  await made.editor.choose("nl");

  expect(made.editor.chosen.value).toBe("");
  expect(made.editor.failure.value).toBe(message);
  expect(made.editor.pending.value).toBe(false);
});

test("an answer for another account than the signed-in one is dropped", async () => {
  const { editor, server, confirmed, signInAs } = device();
  server.pause();

  const chosen = editor.choose("nl");
  signInAs("00000000-0000-4000-8000-00000000000b");
  server.resume();
  await chosen;
  await settled();

  expect(confirmed).toEqual([]);
});

test("a second choice waits for the answer to the first one", async () => {
  const { editor, server, confirmed } = device();
  server.pause();

  const first = editor.choose("nl");
  await editor.choose("en");
  server.resume();
  await first;

  expect(confirmed.map((account) => account.appLanguage)).toEqual([dutch]);
});

test("a sign-in that has ended is told", async () => {
  const { editor, server, expired } = device();
  server.endSignIn();

  await editor.choose("nl");

  expect(expired()).toBe(1);
});
