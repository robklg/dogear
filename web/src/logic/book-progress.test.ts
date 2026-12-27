import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeScheduler, settled } from "../test/fakes";
import { createBehind } from "./behind";
import { createBookProgress } from "./book-progress";
import type { HeldSession, PendingWrite } from "./device-record";
import type { Answer, Statistic } from "./ports";

const session = "00000000-0000-4000-8000-000000000001";
const fox = "00000000-0000-4000-9000-000000000001";
const owl = "00000000-0000-4000-9000-000000000002";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";
const handedIn: HeldSession = {
  id: session,
  bookId: fox,
  startedAt,
  stoppedAt,
  draft: "",
  scanned: true,
  summary: { text: "A fox.", writtenAt },
  left: true,
  setAside: false,
  confirmed: "stop",
  stopPassed: false,
  refusal: null,
};
const summary: PendingWrite = { kind: "summary", readingSessionId: session, text: "A fox.", writtenAt };

function progress(sessions: number, pages: number): Answer<readonly Statistic[]> {
  return {
    kind: "confirmed",
    data: [
      { key: "reading_sessions", value: sessions },
      { key: "pages", value: pages },
    ],
  };
}

function device(...answers: Answer<readonly Statistic[]>[]) {
  const asked: string[] = [];
  const scheduler = fakeScheduler();
  const bookId = signal<string | null>(fox);
  const pendingWrites = signal<readonly PendingWrite[]>([]);
  const waitingSessions = signal<ReadonlySet<string> | null>(new Set());
  const sessions = signal([handedIn]);
  const behind = createBehind({ reading: { sessions, pendingWrites, untold: signal([]) }, waitingSessions });
  const made = createBookProgress({
    behind,
    api: {
      getBookProgress: async (id) => {
        asked.push(id);
        return Promise.resolve(answers.shift() ?? { kind: "unreachable" });
      },
    },
    scheduler,
    reading: { accountId: signal("bookworm"), sessions, pendingWrites },
    bookId,
    waitingSessions,
    maySend: signal(true),
    onNotSignedIn: () => expect.fail("signed out"),
  });
  return { asked, scheduler, bookId, pendingWrites, waitingSessions, progress: made };
}

test("SCREEN-043 the statistics are there once the core server has answered", async () => {
  const { progress: made } = device(progress(2, 30));
  expect(made.statistics.value).toEqual([]);
  expect(made.pages.value).toBeNull();

  await settled();

  expect(made.statistics.value).toContainEqual({ key: "pages", value: "30", name: "statisticPages" });
  expect(made.pages.value).toBe(30);
});

test("SCREEN-043 without a reading session there is no statistic, and no page is known to be read", async () => {
  const { progress: made } = device(progress(0, 0));
  await settled();

  expect(made.statistics.value).toEqual([]);
  expect(made.pages.value).toBe(0);
});

test("SCREEN-043 an unanswered request leaves the statistics absent until its repeat is answered", async () => {
  const { progress: made, scheduler } = device({ kind: "failed" }, progress(1, 8));
  await settled();
  expect(made.statistics.value).toEqual([]);
  expect(made.pages.value).toBeNull();

  scheduler.runNext();
  await settled();

  expect(made.statistics.value).not.toEqual([]);
});

test("SCREEN-043 nothing is asked while no screen shows a book, and another book is asked for by itself", async () => {
  const { progress: made, asked, bookId } = device(progress(1, 8), progress(2, 30));
  bookId.value = null;
  await settled();
  const before = asked.length;
  expect(made.statistics.value).toEqual([]);

  bookId.value = owl;
  await settled();

  expect(asked.slice(before)).toEqual([owl]);
});

test("SCREEN-043 it is asked again once a hand-in is confirmed, and the pages are unknown until then", async () => {
  const { progress: made, asked, pendingWrites } = device(progress(1, 8), progress(2, 30));
  await settled();

  pendingWrites.value = [summary];
  await settled();
  expect(asked).toHaveLength(1);
  expect(made.statistics.value).not.toEqual([]);
  expect(made.pages.value).toBeNull();

  pendingWrites.value = [];
  await settled();
  expect(asked).toHaveLength(2);
  expect(made.pages.value).toBe(30);
});

test("SCREEN-043 it is asked again once the core server knows that the pages are complete", async () => {
  // Until then the core server counts no reading time for the reading session.
  const { progress: made, asked, pendingWrites } = device(progress(1, 8), progress(1, 9));
  await settled();

  const complete: PendingWrite = { kind: "pagesComplete", readingSessionId: session, language: knownLanguage("en") };
  pendingWrites.value = [summary, complete];
  pendingWrites.value = [complete];
  await settled();
  expect(asked).toHaveLength(1);
  expect(made.pages.value).toBeNull();

  pendingWrites.value = [];
  await settled();
  expect(asked).toHaveLength(2);
  expect(made.pages.value).toBe(9);
});

test("SCREEN-043 it is asked again once a photo of the book has its answer", async () => {
  const { progress: made, asked, waitingSessions } = device(progress(1, 8), progress(1, 9));
  await settled();

  waitingSessions.value = new Set([session]);
  expect(made.pages.value).toBeNull();
  waitingSessions.value = new Set();
  await settled();

  expect(asked).toHaveLength(2);
  expect(made.pages.value).toBe(9);
});

test("SCREEN-043 a finish on the device takes the statistics away at once", async () => {
  const { progress: made, pendingWrites } = device(progress(1, 8), progress(0, 0));
  await settled();

  pendingWrites.value = [{ kind: "finish", bookId: fox, finishedAt: writtenAt }];
  expect(made.statistics.value).toEqual([]);
  pendingWrites.value = [];
  // The answer from before the finish does not come back.
  expect(made.statistics.value).toEqual([]);
  await settled();

  expect(made.statistics.value).toEqual([]);
  expect(made.pages.value).toBe(0);
});

test("SCREEN-043 a write for another book changes nothing", async () => {
  const { progress: made, asked, pendingWrites } = device(progress(1, 8));
  await settled();

  pendingWrites.value = [{ kind: "finish", bookId: owl, finishedAt: writtenAt }];
  expect(made.pages.value).toBe(8);
  pendingWrites.value = [];
  await settled();

  expect(asked).toEqual([fox]);
});

test("SCREEN-088 the whole book progress is known once answered, not while something lacks, nor until the next answer", async () => {
  const { progress: made, pendingWrites, waitingSessions } = device(progress(1, 8), progress(1, 9));
  expect(made.known.value).toBeNull();
  await settled();
  expect(made.known.value?.statistics).toContainEqual({ key: "pages", value: 8 });
  const first = made.known.value;

  waitingSessions.value = new Set([session]);
  expect(made.known.value).toBeNull();
  waitingSessions.value = new Set();
  // The answer from before lacks the photo.
  expect(made.known.value).toBeNull();
  expect(first?.isWhole()).toBe(false);
  await settled();
  expect(made.known.value?.statistics).toContainEqual({ key: "pages", value: 9 });

  pendingWrites.value = [{ kind: "finish", bookId: fox, finishedAt: writtenAt }];
  expect(made.known.value).toBeNull();
});
