import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeCoreServer, settled, type FakeCoreServer } from "../test/fakes";
import { createBookLanguagesEditor, type BookLanguagesEditor } from "./book-languages";
import type { Account } from "./ports";

const dutch = knownLanguage("nl");
const english = knownLanguage("en");
const german = knownLanguage("de");
const spanish = knownLanguage("es");

const reader: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "reader",
  role: "reader",
  bookLanguages: [english, german],
  tier: "navigator",
  goals: [],
};

interface Device {
  readonly server: FakeCoreServer;
  readonly editor: BookLanguagesEditor;
  /** The accounts that the core server confirmed after a change. */
  readonly confirmed: Account[];
  readonly expired: () => number;
}

function device(account: Account = reader): Device {
  const server = fakeCoreServer([account]);
  server.holdSignIn(account);
  const held = signal(account.bookLanguages);
  const confirmed: Account[] = [];
  let expired = 0;
  const editor = createBookLanguagesEditor({
    api: server,
    accountId: () => account.id,
    held,
    fallback: signal(dutch),
    onConfirmed: (changed) => {
      held.value = changed.bookLanguages;
      confirmed.push(changed);
    },
    onNotSignedIn: () => {
      expired += 1;
    },
  });
  return { server, editor, confirmed, expired: () => expired };
}

test("SCREEN-012 a language is added last, and the whole list is sent", async () => {
  const { editor, confirmed } = device();

  await editor.add(dutch);

  expect(editor.languages.value).toEqual([english, german, dutch]);
  expect(confirmed.map((account) => account.bookLanguages)).toEqual([[english, german, dutch]]);
});

test("SCREEN-012 a language is removed, and the others stay in order", async () => {
  const { editor } = device();

  await editor.remove(english);

  expect(editor.languages.value).toEqual([german]);
});

test("SCREEN-012 the last language is not removed, and nothing is sent", async () => {
  const { editor, confirmed } = device({ ...reader, bookLanguages: [german] });

  await editor.remove(german);

  expect(editor.languages.value).toEqual([german]);
  expect(confirmed).toEqual([]);
});

test("a language that the list holds is not added again", async () => {
  const { editor, confirmed } = device();

  await editor.add(english);

  expect(confirmed).toEqual([]);
});

test("SCREEN-014 an account without book languages has the language of the app, and adding keeps it first", async () => {
  const { editor } = device({ ...reader, bookLanguages: [] });
  expect(editor.languages.value).toEqual([dutch]);

  await editor.add(spanish);

  expect(editor.languages.value).toEqual([dutch, spanish]);
});

test("a change waits for its answer, and no second change leaves meanwhile", async () => {
  const { server, editor, confirmed } = device();
  server.pause();

  const first = editor.add(dutch);
  const second = editor.add(spanish);
  expect(editor.pending.value).toBe(true);
  server.resume();
  await Promise.all([first, second]);

  expect(editor.pending.value).toBe(false);
  expect(confirmed.map((account) => account.bookLanguages)).toEqual([[english, german, dutch]]);
});

test("a rejection keeps what the core server holds and tells the code", async () => {
  const { server, editor, confirmed } = device();
  server.rejectNextBookLanguages("book_languages_too_many");

  await editor.add(dutch);

  expect(editor.languages.value).toEqual([english, german]);
  expect(editor.failure.value).toBe("rejectionBookLanguagesTooMany");
  expect(confirmed).toEqual([]);

  await editor.add(dutch);
  expect(editor.failure.value).toBeNull();
});

test("an outage keeps what the core server holds and asks to try again", async () => {
  const { server, editor } = device();
  server.goDown();

  await editor.add(dutch);

  expect(editor.languages.value).toEqual([english, german]);
  expect(editor.failure.value).toBe("tryAgainLater");
});

test("an answer of not signed in is passed on", async () => {
  const { server, editor, expired } = device();
  server.endSignIn();

  await editor.add(dutch);

  expect(expired()).toBe(1);
  expect(editor.languages.value).toEqual([english, german]);
});

test("SCREEN-028 before the sign-in is confirmed a change is not sent, and the editor says why", async () => {
  const server = fakeCoreServer([reader]);
  server.holdSignIn(reader);
  const confirmed: Account[] = [];
  const editor = createBookLanguagesEditor({
    api: server,
    accountId: () => null,
    held: signal([english]),
    fallback: signal(dutch),
    onConfirmed: (account) => confirmed.push(account),
    onNotSignedIn: () => undefined,
  });

  await editor.add(dutch);

  expect(editor.languages.value).toEqual([english]);
  expect(editor.failure.value).toBe("tryAgainLater");
  expect(confirmed).toEqual([]);
});

test("a refusal of a reader for another account is told as not a parent", async () => {
  const other: Account = { ...reader, id: "00000000-0000-4000-8000-00000000000b", name: "other" };
  const server = fakeCoreServer([reader, other]);
  server.holdSignIn(reader);
  const held = signal(other.bookLanguages);
  const editor = createBookLanguagesEditor({
    api: server,
    accountId: () => other.id,
    held,
    fallback: signal(dutch),
    onConfirmed: () => undefined,
    onNotSignedIn: () => undefined,
  });

  await editor.add(dutch);
  await settled();

  expect(editor.failure.value).toBe("rejectionNotAParent");
});
