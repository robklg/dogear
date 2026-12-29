import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeStorage } from "../test/fakes";
import { chosenReaderSessionKey, createChosenReaderSession } from "./chosen-reader-session";

const one = "00000000-0000-4000-8000-00000000000c";
const other = "00000000-0000-4000-8000-00000000000d";
const child = "00000000-0000-4000-8000-00000000000a";
const session = "00000000-0000-4000-8000-000000000001";

test("SCREEN-105 the chosen reading session is kept with its reader, for each account, as identifiers only", () => {
  const storage = fakeStorage();
  const accountId = signal<string | null>(one);
  const chosen = createChosenReaderSession({ storage, accountId });
  expect(chosen.held.value).toEqual({ accountId: one, readerId: null, readingSessionId: null });

  chosen.choose(child, session);

  expect(chosen.held.value).toEqual({ accountId: one, readerId: child, readingSessionId: session });
  expect(storage.getItem(chosenReaderSessionKey(one))).toBe(
    JSON.stringify({ readerId: child, readingSessionId: session }),
  );

  accountId.value = other;
  expect(chosen.held.value).toEqual({ accountId: other, readerId: null, readingSessionId: null });
  accountId.value = one;
  expect(chosen.held.value?.readingSessionId).toBe(session);
});

test("SCREEN-105 without an account no chosen reading session is read or written", () => {
  const chosen = createChosenReaderSession({ storage: fakeStorage(), accountId: signal<string | null>(null) });

  chosen.choose(child, session);

  expect(chosen.held.value).toBeNull();
});
