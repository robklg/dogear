import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeCoreServer, settled, type FakeCoreServer } from "../test/fakes";
import { createGoalsEditor, type GoalsEditor } from "./goals-editor";
import type { Account, AccountApi } from "./ports";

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
  readonly editor: GoalsEditor;
  /** The goals of each change, in the order in which they were sent. */
  readonly sent: string[][];
  readonly held: () => readonly string[];
  readonly signInAs: (id: string | null) => void;
  readonly expired: () => number;
}

function device(goals: readonly string[] = []): Device {
  const account = { ...reader, goals };
  const server = fakeCoreServer([account]);
  server.holdSignIn(account);
  const sent: string[][] = [];
  const api: Pick<AccountApi, "setGoals"> = {
    setGoals: async (chosen) => {
      sent.push([...chosen]);
      return server.setGoals(chosen);
    },
  };
  const held = signal<readonly string[]>(goals);
  let signedIn: string | null = reader.id;
  let expired = 0;
  const editor = createGoalsEditor({
    api,
    accountId: () => signedIn,
    held,
    onConfirmed: (changed) => {
      held.value = changed.goals;
    },
    onNotSignedIn: () => {
      expired += 1;
    },
  });
  return {
    server,
    editor,
    sent,
    held: () => held.value,
    signInAs: (id) => {
      signedIn = id;
    },
    expired: () => expired,
  };
}

test("SCREEN-053 a tap chooses a skill, and a second tap takes it away", async () => {
  const { editor, held } = device(["vocabulary"]);

  await editor.toggle("reading_speed");
  expect(editor.chosen.value).toEqual(["vocabulary", "reading_speed"]);
  expect(held()).toEqual(["vocabulary", "reading_speed"]);

  await editor.toggle("vocabulary");
  expect(held()).toEqual(["reading_speed"]);
});

test("SCREEN-053 two taps during one request end with both skills, in two requests", async () => {
  const { editor, server, sent, held } = device();
  server.pause();

  const first = editor.toggle("comprehension");
  const second = editor.toggle("vocabulary");
  expect(editor.chosen.value).toEqual(["vocabulary", "comprehension"]);
  expect(editor.pending.value).toBe(true);
  server.resume();
  await Promise.all([first, second]);
  await settled();

  expect(sent).toEqual([["comprehension"], ["vocabulary", "comprehension"]]);
  expect(held()).toEqual(["vocabulary", "comprehension"]);
  expect(editor.pending.value).toBe(false);
});

test("SCREEN-053 the last goal stays, and the reader is told to choose one", async () => {
  const { editor, held } = device(["comprehension"]);

  await editor.toggle("comprehension");

  expect(editor.chosen.value).toEqual(["comprehension"]);
  expect(held()).toEqual(["comprehension"]);
  expect(editor.failure.value).toBe("rejectionGoalsEmpty");
});

test.each<[string, (made: Device) => void, string]>([
  [
    "a refusal",
    (made) => {
      made.server.rejectNextGoals("account_not_found");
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
])("SCREEN-053 after %s the editor shows what the core server holds, and says why", async (_case, prepare, message) => {
  const made = device(["vocabulary"]);
  prepare(made);

  await made.editor.toggle("comprehension");

  expect(made.editor.chosen.value).toEqual(["vocabulary"]);
  expect(made.editor.failure.value).toBe(message);
  expect(made.editor.pending.value).toBe(false);
});

test("SCREEN-053 nothing is sent before the sign-in is confirmed", async () => {
  const { editor, sent, signInAs } = device();
  signInAs(null);

  await editor.toggle("comprehension");

  expect(sent).toEqual([]);
});

test("SCREEN-053 an answer after another account signed in changes nothing", async () => {
  const { editor, server, held, signInAs } = device();
  server.pause();

  const chosen = editor.toggle("comprehension");
  signInAs("00000000-0000-4000-8000-00000000000b");
  server.resume();
  await chosen;
  await settled();

  expect(held()).toEqual([]);
  expect(editor.pending.value).toBe(false);
});

test("SCREEN-053 a sign-in that has ended is told", async () => {
  const { editor, server, expired } = device();
  server.endSignIn();

  await editor.toggle("comprehension");

  expect(expired()).toBe(1);
});

test("a skill that the app does not know shows no goal and is not sent", async () => {
  const { editor, sent } = device(["spelling", "vocabulary"]);
  expect(editor.chosen.value).toEqual(["vocabulary"]);

  await editor.toggle("comprehension");

  expect(sent).toEqual([["vocabulary", "comprehension"]]);
});
