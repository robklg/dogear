import { expect, test } from "vitest";

import { fakeStorage } from "../test/fakes";
import { takeFaults } from "./faults";
import { keepBookmarks, storedBookmarks } from "./stored-bookmarks";

const account = "00000000-0000-4000-8000-00000000000a";
const kept = {
  bookId: "00000000-0000-4000-8000-00000000000b",
  readingSessionId: "00000000-0000-4000-8000-000000000001",
  startedAt: "2026-03-14T16:00:00.000Z",
  stoppedAt: "2026-03-14T16:20:00.000Z",
  hasStory: false,
};

test("SCREEN-059 bookmarks that an earlier version kept with a score in stars are read without a fault", () => {
  const storage = fakeStorage();
  const earlier = [{ ...kept, score: { unit: "stars", amount: 4 }, openQuestions: false }];
  storage.setItem(`dogear.bookmarks.${account}`, JSON.stringify(earlier));
  takeFaults();

  expect(storedBookmarks(storage, account)).toEqual(earlier);
  expect(takeFaults()).toEqual([]);
});

test("what a kept bookmark earned is read, and a value that is none records a fault", () => {
  const storage = fakeStorage();
  const earned = { points: 20, parts: [{ key: "reading", points: 20, limited: true }] };
  keepBookmarks(storage, account, [{ ...kept, earned }]);
  takeFaults();
  expect(storedBookmarks(storage, account)).toEqual([{ ...kept, earned }]);

  storage.setItem(`dogear.bookmarks.${account}`, JSON.stringify([{ ...kept, earned: { points: "20", parts: [] } }]));

  expect(storedBookmarks(storage, account)).toBeNull();
  expect(takeFaults()).toMatchObject([{ kind: "unreadableStoredValue" }]);
});
