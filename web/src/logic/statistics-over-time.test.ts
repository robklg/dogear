import { signal } from "@preact/signals";
import { describe, expect, test, vi } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeBookId, fakeClock, fakeScheduler, fakeStorage, settled } from "../test/fakes";
import { createAverageChoice } from "./average-choice";
import { createBehind } from "./behind";
import type { PendingWrite } from "./device-record";
import { takeFaults } from "./faults";
import type { Answer, ReadingSessionStatistics } from "./ports";
import { createStatisticsOverTime, shownOverTime } from "./statistics-over-time";

const account = "00000000-0000-4000-8000-00000000000a";
const other = "00000000-0000-4000-8000-00000000000c";
const key = `dogear.averageOver.${account}`;

function session(day: string, over: Partial<ReadingSessionStatistics> = {}): ReadingSessionStatistics {
  return {
    bookId: fakeBookId(1),
    day,
    language: knownLanguage("en"),
    startsBook: false,
    statistics: [
      { key: "reading_minutes", value: 20 },
      { key: "reading_speed", value: 100 },
      { key: "understanding", value: 100 },
    ],
    ...over,
  };
}

// The fake clock starts on 14 March 2026.
const recorded = [session("2026-03-02"), session("2026-03-03"), session("2026-03-04")];

const confirmed = (sessions: readonly ReadingSessionStatistics[]): Answer<readonly ReadingSessionStatistics[]> => ({
  kind: "confirmed",
  data: sessions,
});

function made(storage = fakeStorage()) {
  const getStatistics = vi.fn(async () => Promise.resolve(confirmed(recorded)));
  const reading = { accountId: signal<string | null>(account), pendingWrites: signal<readonly PendingWrite[]>([]) };
  const behind = createBehind({
    reading: {
      sessions: signal([]),
      pendingWrites: reading.pendingWrites,
      untold: signal([]),
    },
    waitingSessions: signal(new Set<string>()),
  });
  const shown = signal(false);
  const maySend = signal(true);
  const unanswered = signal(false);
  const scheduler = fakeScheduler();
  const statistics = createStatisticsOverTime({
    api: { getStatistics, listDaysRead: async () => Promise.resolve({ kind: "confirmed", data: [] }) },
    behind,
    average: createAverageChoice({ storage, accountId: reading.accountId }),
    scheduler,
    reading,
    clock: fakeClock(),
    shown,
    titleOf: () => "The Fox and the Crow",
    goals: signal([]),
    maySend,
    unanswered,
    onNotSignedIn: () => undefined,
  });
  const open = async (): Promise<void> => {
    shown.value = true;
    await settled();
  };
  return { statistics, getStatistics, reading, shown, maySend, unanswered, scheduler, storage, open };
}

test("STAT-004 the statistics are asked for on opening the screen and not before", async () => {
  const { getStatistics, statistics, open } = made();
  await settled();
  expect(getStatistics).not.toHaveBeenCalled();

  await open();

  expect(getStatistics).toHaveBeenCalledTimes(1);
  expect(statistics.shown.value?.weeks.now.map(({ value }) => value)).toEqual(["0", "0 min"]);
});

test("SCREEN-089 an answer from before a hand-in gives no reading sessions of a book, and the graphs go on showing", async () => {
  const { statistics, reading, shown, open } = made();
  await open();
  expect(statistics.sessionsFor(fakeBookId(1))).toEqual(recorded);
  shown.value = false;

  // A hand-in of a reading session that the device forgot counts for every book.
  reading.pendingWrites.value = [
    {
      kind: "summary",
      readingSessionId: "one",
      text: "",
      writtenAt: "2026-03-14T16:00:00.000Z",
    },
  ];
  expect(statistics.sessionsFor(fakeBookId(1))).toBeNull();
  reading.pendingWrites.value = [];
  await settled();

  expect(statistics.sessionsFor(fakeBookId(1))).toBeNull();
  expect(statistics.shown.value).not.toBeNull();

  await open();
  expect(statistics.sessionsFor(fakeBookId(1))).toEqual(recorded);
});

test("STAT-004 another number or language asks for nothing again", async () => {
  const { getStatistics, statistics, open } = made();
  await open();

  statistics.chooseAverage("10");
  statistics.chooseLanguage(knownLanguage("nl"));
  await settled();

  expect(getStatistics).toHaveBeenCalledTimes(1);
  expect(statistics.shown.value?.averageOver).toBe(10);
});

test("STAT-004 each opening asks again, and keeps what it had meanwhile", async () => {
  const { getStatistics, statistics, shown, open } = made();
  await open();
  shown.value = false;
  getStatistics.mockReturnValue(new Promise(() => undefined));

  await open();

  expect(getStatistics).toHaveBeenCalledTimes(2);
  expect(statistics.shown.value).not.toBeNull();
});

test.each([
  { kind: "summary", readingSessionId: "r", text: "", writtenAt: "2026-03-14T16:00:00.000Z" },
  { kind: "finish", bookId: "b", finishedAt: "2026-03-14T16:00:00.000Z" },
] as const)("STAT-004 an answered $kind asks again while the screen shows", async (write) => {
  const { getStatistics, reading, shown, open } = made();
  await open();

  reading.pendingWrites.value = [write];
  reading.pendingWrites.value = [];
  await settled();
  expect(getStatistics).toHaveBeenCalledTimes(2);

  shown.value = false;
  reading.pendingWrites.value = [write];
  reading.pendingWrites.value = [];
  await settled();
  expect(getStatistics).toHaveBeenCalledTimes(2);
});

test("STAT-004 an unreachable core server says so, and the graphs come with the next wake", async () => {
  const { getStatistics, statistics, open } = made();
  getStatistics.mockResolvedValueOnce({ kind: "unreachable" });

  await open();
  expect(statistics.notice.value).toBe("statisticsOffline");
  expect(statistics.shown.value).toBeNull();

  await statistics.wake();
  await settled();

  expect(statistics.notice.value).toBeNull();
  expect(statistics.shown.value).not.toBeNull();
});

test("STAT-004 nothing is asked while the sign-in is not confirmed", async () => {
  const { getStatistics, statistics, maySend, unanswered, open } = made();
  maySend.value = false;
  await open();

  expect(getStatistics).not.toHaveBeenCalled();
  expect(statistics.notice.value).toBe("statisticsAwaited");

  unanswered.value = true;
  expect(statistics.notice.value).toBe("statisticsOffline");
});

test("STAT-004 another account sees nothing of the one before", async () => {
  const { getStatistics, statistics, reading, open } = made();
  await open();
  getStatistics.mockReturnValue(new Promise(() => undefined));

  reading.accountId.value = other;
  await settled();

  expect(statistics.shown.value).toBeNull();
});

test("SCREEN-071 without a reading session of the year nothing is shown", async () => {
  const { getStatistics, statistics, open } = made();
  getStatistics.mockResolvedValue(confirmed([session("2025-03-01")]));

  await open();

  expect(statistics.shown.value).toBeNull();
  expect(statistics.notice.value).toBe("statisticsEmpty");
});

describe("DEVICE-018 the number of the average", () => {
  test("is 30 without a choice", async () => {
    const { statistics, open } = made();
    await open();

    expect(statistics.shown.value?.averageOver).toBe(30);
  });

  test("is there after a reload and a sign-out, and not for another account", async () => {
    const storage = fakeStorage();
    const first = made(storage);
    await first.open();
    first.statistics.chooseAverage("20");

    const second = made(storage);
    await second.open();
    expect(second.statistics.shown.value?.averageOver).toBe(20);

    second.reading.accountId.value = null;
    second.reading.accountId.value = account;
    await settled();
    expect(second.statistics.shown.value?.averageOver).toBe(20);

    second.reading.accountId.value = other;
    await settled();
    expect(second.statistics.shown.value?.averageOver).toBe(30);
  });

  test("takes 30 for a number that is no choice, without a fault", async () => {
    const storage = fakeStorage();
    storage.setItem(key, "25");

    const { statistics, open } = made(storage);
    await open();

    expect(statistics.shown.value?.averageOver).toBe(30);
    expect(takeFaults()).toEqual([]);
  });

  test("records a fault for a text and takes 30", async () => {
    const storage = fakeStorage();
    storage.setItem(key, '"ten"');

    const { statistics, open } = made(storage);
    await open();

    expect(statistics.shown.value?.averageOver).toBe(30);
    expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "averageOver" }]);
  });

  test("keeps the choice for the page where the storage refuses", async () => {
    const storage = fakeStorage();
    const { statistics, open } = made(storage);
    await open();
    storage.refuseWrites();

    statistics.chooseAverage("50");

    expect(statistics.shown.value?.averageOver).toBe(50);
    expect(takeFaults()).toMatchObject([{ kind: "storageRefused", action: "write" }]);
  });
});

const input = {
  today: "2026-03-14",
  days: [] as readonly { readonly day: string; readonly minutes: number }[],
  goals: [] as readonly string[],
  language: null,
  count: 30,
  locale: "en" as const,
  titleOf: (): string | null => null,
};

test("SCREEN-069 one language has no chips", () => {
  expect(shownOverTime({ ...input, sessions: recorded })?.languages).toEqual([]);
});

test("SCREEN-069 the language of the last reading session is chosen first, and the weeks count every language", () => {
  const dutch = session("2026-03-05", { language: knownLanguage("nl"), startsBook: true });

  const shown = shownOverTime({ ...input, sessions: [...recorded, dutch] });

  expect(shown?.languages.map(({ name, chosen }) => [name, chosen])).toEqual([
    ["English", false],
    ["Dutch", true],
  ]);
  expect(shown?.books).toEqual([]);
  expect(shown?.others[1]?.lines[0]?.change.values["count"]).toBe("1");
  const english = shownOverTime({ ...input, sessions: [...recorded, dutch], language: knownLanguage("en") });
  expect(english?.others[1]?.lines[0]?.change.values["count"]).toBe("3");
  expect(english?.weeks).toEqual(shown?.weeks);
});

test("SCREEN-067 the books that start in a drawn line are listed, one that the device lacks as a book", () => {
  const sessions = [1, 2, 3, 4, 5].map((day) => session(`2026-03-0${String(day)}`, { startsBook: day === 1 }));

  expect(shownOverTime({ ...input, sessions })?.books).toEqual([
    { number: 1, message: "graphBook", values: { title: "A book", day: "March 1" } },
  ]);
});
