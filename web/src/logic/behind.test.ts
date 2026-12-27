import { effect, signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { createBehind } from "./behind";
import type { HeldSession, PendingWrite } from "./device-record";

const id = "00000000-0000-4000-8000-000000000001";
const other = "00000000-0000-4000-8000-000000000002";
const fox = "00000000-0000-4000-9000-000000000001";
const owl = "00000000-0000-4000-9000-000000000002";
const startedAt = "2026-03-14T16:00:00.000Z";
const stoppedAt = "2026-03-14T16:20:00.000Z";
const writtenAt = "2026-03-14T16:25:00.000Z";

const handedIn: HeldSession = {
  id,
  bookId: fox,
  startedAt,
  stoppedAt,
  draft: "",
  scanned: true,
  summary: { text: "A fox.", writtenAt },
  left: true,
  setAside: false,
  confirmed: "summary",
  stopPassed: false,
  refusal: null,
  pagesTold: true,
};
const summary: PendingWrite = {
  kind: "summary",
  readingSessionId: id,
  text: "A fox.",
  writtenAt,
};
const complete: PendingWrite = {
  kind: "pagesComplete",
  readingSessionId: id,
  language: knownLanguage("en"),
};

interface Held {
  readonly waiting?: ReadonlySet<string> | null;
  readonly sessions?: readonly HeldSession[];
}

function device({
  waiting = new Set<string>(),
  sessions = [handedIn],
}: Held = {}) {
  const held = signal<readonly HeldSession[]>(sessions);
  const pendingWrites = signal<readonly PendingWrite[]>([]);
  const untold = signal<readonly string[]>([]);
  const waitingSessions = signal<ReadonlySet<string> | null>(waiting);
  const behind = createBehind({
    reading: { sessions: held, pendingWrites, untold },
    waitingSessions,
  });
  return { behind, sessions: held, pendingWrites, untold, waitingSessions };
}

test("SCREEN-088 a device that holds nothing lacks nothing", () => {
  const { behind } = device();

  expect(behind.lacks(fox)).toBe(false);
  expect(behind.mark()(fox)).toBe(true);
});

test.each([
  ["a start", { kind: "start", readingSessionId: id, bookId: fox, startedAt }],
  ["a stop", { kind: "stop", readingSessionId: id, stoppedAt }],
  ["a hand-in", summary],
  ["an unanswered message of complete pages", complete],
] as const)("SCREEN-088 %s without an answer lacks", (_case, write) => {
  const { behind, pendingWrites } = device();

  pendingWrites.value = [write];

  expect(behind.lacks(fox)).toBe(true);
  expect(behind.lacks(owl)).toBe(false);
});

test("SCREEN-088 a waiting photo or removal and an untold reading session lack", () => {
  const { behind, waitingSessions, untold } = device();

  waitingSessions.value = new Set([id]);
  expect(behind.lacks(fox)).toBe(true);
  expect(behind.lacks(owl)).toBe(false);

  waitingSessions.value = new Set();
  untold.value = [id];
  expect(behind.lacks(fox)).toBe(true);
});

test("SCREEN-088 an unsent answer, a stated time and a finish lack nothing", () => {
  const { behind, pendingWrites } = device();

  pendingWrites.value = [
    { kind: "answer", readingSessionId: id, questionId: "q", option: 0 },
    { kind: "readingTime", readingSessionId: id, minutes: 5 },
    { kind: "finish", bookId: fox, finishedAt: writtenAt },
  ];

  expect(behind.lacks(fox)).toBe(false);
});

test("SCREEN-088 a reading session that is not handed in lacks nothing", () => {
  const { behind, pendingWrites, waitingSessions } = device({
    sessions: [{ ...handedIn, summary: null }],
  });

  pendingWrites.value = [{ kind: "stop", readingSessionId: id, stoppedAt }];
  waitingSessions.value = new Set([id]);

  expect(behind.lacks(fox)).toBe(false);
});

test("SCREEN-088 one that the core server refused for good does not count", () => {
  const refusal = {
    step: "summary",
    code: "reading_session_conflict",
    final: true,
    dismissed: false,
  } as const;
  const { behind, waitingSessions, untold } = device({
    sessions: [{ ...handedIn, refusal }],
  });

  waitingSessions.value = new Set([id]);
  untold.value = [id];

  expect(behind.lacks(fox)).toBe(false);
});

test("SCREEN-088 a write of a reading session that the device forgot counts for every book", () => {
  const { behind, pendingWrites } = device();

  pendingWrites.value = [{ ...complete, readingSessionId: other }];

  expect(behind.lacks(fox)).toBe(true);
  expect(behind.lacks(owl)).toBe(true);
});

test("SCREEN-088 an answer asked for before or during a lack is not whole once it ended, and one after it is", () => {
  const { behind, pendingWrites } = device();

  const before = behind.mark();
  pendingWrites.value = [summary];
  const during = behind.mark();
  pendingWrites.value = [];
  const after = behind.mark();

  expect(before(fox)).toBe(false);
  expect(during(fox)).toBe(false);
  expect(after(fox)).toBe(true);
  expect(before(owl)).toBe(true);
});

test("SCREEN-088 a lack of a forgotten reading session makes every earlier answer not whole", () => {
  const { behind, pendingWrites } = device();
  const before = behind.mark();

  pendingWrites.value = [{ ...complete, readingSessionId: other }];
  pendingWrites.value = [];

  expect(before(fox)).toBe(false);
  expect(before(owl)).toBe(false);
});

test("SCREEN-088 photos that become known late and wait make an earlier answer not whole", () => {
  const { behind, waitingSessions } = device({ waiting: null });
  expect(behind.lacks(fox)).toBe(true);
  expect(behind.holds(fox)).toBe(false);
  const early = behind.mark();
  const earlyOfOwl = behind.mark();

  // A store that was not read yet is no lack of an answer.
  waitingSessions.value = new Set();
  expect(early(fox)).toBe(true);

  waitingSessions.value = new Set([id]);
  waitingSessions.value = new Set();
  expect(early(fox)).toBe(false);
  expect(earlyOfOwl(owl)).toBe(true);
});

test("SCREEN-088 whether an answer is whole can be watched", () => {
  const { behind, pendingWrites } = device();
  const whole = behind.mark();
  const seen: boolean[] = [];

  const stop = effect(() => {
    seen.push(whole(fox));
  });
  pendingWrites.value = [summary];
  stop();

  expect(seen).toEqual([true, false]);
});

test("SCREEN-088 a photo answered after the pages were told is told of, and none before", () => {
  const { behind, waitingSessions, untold } = device();
  const told: string[] = [];
  behind.onLatePhotos((bookId) => told.push(bookId));

  untold.value = [id];
  waitingSessions.value = new Set([id]);
  waitingSessions.value = new Set();
  expect(told).toEqual([]);

  untold.value = [];
  waitingSessions.value = new Set([id]);
  expect(told).toEqual([]);
  waitingSessions.value = new Set();
  expect(told).toEqual([fox]);
});
