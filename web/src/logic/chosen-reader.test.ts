import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { fakeStorage } from "../test/fakes";
import { chosenReaderKey, createChosenReader } from "./chosen-reader";

const one = "00000000-0000-4000-8000-00000000000c";
const other = "00000000-0000-4000-8000-00000000000d";
const child = "00000000-0000-4000-8000-00000000000a";

test("SCREEN-015 the choice is kept on the device as an identifier, for each account", () => {
  const storage = fakeStorage();
  const accountId = signal<string | null>(one);
  const chosen = createChosenReader({ storage, accountId });
  expect(chosen.held.value).toEqual({ accountId: one, readerId: null });

  chosen.choose(child);

  expect(chosen.held.value).toEqual({ accountId: one, readerId: child });
  expect(storage.getItem(chosenReaderKey(one))).toBe(JSON.stringify({ readerId: child }));

  accountId.value = other;
  expect(chosen.held.value).toEqual({ accountId: other, readerId: null });

  accountId.value = one;
  expect(chosen.held.value).toEqual({ accountId: one, readerId: child });
});

test("SCREEN-015 without an account no choice is read or written", () => {
  const storage = fakeStorage();
  const chosen = createChosenReader({ storage, accountId: signal<string | null>(null) });

  chosen.choose(child);

  expect(chosen.held.value).toBeNull();
});
