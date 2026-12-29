import { signal } from "@preact/signals";
import { afterEach, expect, test } from "vitest";

import { locale } from "../messages";
import { fakeBookId, fakeClock, fakeScheduler, settled } from "../test/fakes";
import type { Answer, ReadingSessionOfReader, ReadingSessionsOfReader } from "./ports";
import { createReaderBookSessions, createReaderDays, type ShownDays } from "./reader-sessions";

const DAY = 86_400_000;
const reader = "00000000-0000-4000-8000-00000000000a";
const sibling = "00000000-0000-4000-8000-00000000000b";
const account = "00000000-0000-4000-8000-00000000000c";

afterEach(() => {
  locale.value = "en";
});

/** The date this many days before Saturday March 14, 2026, the day of the fake clock. */
function before(days: number): string {
  return new Date(Date.parse("2026-03-14T00:00:00Z") - days * DAY).toISOString().slice(0, 10);
}

let made = 0;

function session(daysAgo: number, hour = 10, told: Partial<ReadingSessionOfReader> = {}): ReadingSessionOfReader {
  made += 1;
  return {
    id: `session-${String(made)}`,
    book: { id: fakeBookId(1), title: "The Fox and the Crow", language: null as never, hasCover: false },
    day: before(daysAgo),
    startedAt: `${before(daysAgo)}T${String(hour).padStart(2, "0")}:00:00.000Z`,
    handedIn: true,
    statistics: [{ key: "reading_minutes", value: 20 }],
    ...told,
  };
}

function times(count: number, daysAgo: number): ReadingSessionOfReader[] {
  return Array.from({ length: count }, () => session(daysAgo));
}

/** A core server that holds these reading sessions of each reader, the newest first. */
function server(held: Record<string, ReadingSessionOfReader[]>) {
  const asked: number[] = [];
  let down = false;
  let gate: Promise<void> = Promise.resolve();
  return {
    held,
    asked,
    goDown: () => {
      down = true;
    },
    goUp: () => {
      down = false;
    },
    /** Hold each answer back until the returned function is called. */
    delay: (): (() => void) => {
      let release: () => void = () => undefined;
      gate = new Promise((resolve) => {
        release = resolve;
      });
      return () => {
        release();
      };
    },
    api: {
      listReadingSessionsOfReader: async (
        readerId: string,
        page: number,
        bookId?: string,
      ): Promise<Answer<ReadingSessionsOfReader>> => {
        asked.push(page);
        const all = (held[readerId] ?? []).filter((each) => bookId === undefined || each.book.id === bookId);
        const data = { readingSessions: all.slice((page - 1) * 50, page * 50), more: all.length > page * 50 };
        await gate;
        return down ? { kind: "unreachable" } : { kind: "confirmed", data };
      },
    },
  };
}

function ports(core: ReturnType<typeof server>) {
  const readerId = signal<string | null>(reader);
  const shown = signal(true);
  const maySend = signal(true);
  const clock = fakeClock();
  const scheduler = fakeScheduler();
  return {
    api: core.api,
    scheduler,
    accountId: signal<string | null>(account),
    readerId,
    shown,
    maySend,
    unanswered: signal(false),
    clock,
    onNotSignedIn: () => undefined,
  };
}

async function days(sessions: ReadingSessionOfReader[], overviewNotice: "readerReadingOffline" | null = null) {
  const core = server({ [reader]: sessions });
  const given = ports(core);
  const logic = createReaderDays({ ...given, overviewNotice: signal(overviewNotice) });
  await settled();
  return { core, logic, ...given };
}

function daysShown(shown: ShownDays | null): number[] {
  return shown?.kind === "days" ? shown.days.map((each) => each.sessions.length) : [];
}

function datesOf(shown: ShownDays | null): string[] {
  return shown?.kind === "days" ? shown.days.map((each) => each.day) : [];
}

test("SCREEN-103 the days of the last two weeks, the newest first, with the figures of each reading session", async () => {
  const figures = [
    { key: "reading_minutes", value: 25 },
    { key: "understanding", value: 67 },
    { key: "points", value: 9 },
    { key: "pages", value: 3 },
  ];
  const { logic } = await days([
    session(0, 16, { statistics: figures }),
    session(0, 9, { handedIn: false }),
    session(2),
    session(13),
    session(14),
  ]);

  expect(datesOf(logic.shown.value)).toEqual([before(0), before(2), before(13)]);
  expect(logic.shown.value).toMatchObject({ days: [{ name: "Saturday, March 14" }, {}, {}] });
  const rows = logic.shown.value?.kind === "days" ? logic.shown.value.days[0]?.sessions : undefined;
  expect(rows).toHaveLength(2);
  expect(rows?.[0]).toMatchObject({ title: "The Fox and the Crow", unfinished: false });
  expect(rows?.[0]?.statistics.map(({ key, value }) => [key, value])).toEqual([
    ["reading_minutes", "25 min"],
    ["understanding", "67%"],
    ["points", "9"],
  ]);
  expect(rows?.[1]).toMatchObject({ unfinished: true });
  expect(rows?.[1]?.statistics.map(({ key }) => key)).toEqual(["reading_minutes"]);
  expect(logic.earlier.value).toBe("offered");
});

test("SCREEN-103 a day of another year says so", async () => {
  const { logic } = await days([session(0), session(400)]);
  logic.showEarlier();

  expect(logic.shown.value).toMatchObject({ days: [{}, { name: "Friday, February 7, 2025" }] });
});

test("SCREEN-103 each press shows the two weeks from the newest hidden day on, also after a gap", async () => {
  const { logic, core } = await days([session(1), session(100), session(112), session(114), session(300)]);
  expect(daysShown(logic.shown.value)).toEqual([1]);

  logic.showEarlier();
  expect(datesOf(logic.shown.value)).toEqual([before(1), before(100), before(112)]);
  expect(logic.earlier.value).toBe("offered");
  logic.showEarlier();
  logic.showEarlier();
  expect(daysShown(logic.shown.value)).toHaveLength(5);
  expect(logic.earlier.value).toBe("none");
  expect(core.asked).toEqual([1]);
});

test("SCREEN-103 no reading in two weeks, and no reading at all", async () => {
  const none = await days([]);
  expect(none.logic.shown.value).toEqual({ kind: "none" });
  expect(none.logic.earlier.value).toBe("none");

  const old = await days([session(30)]);
  expect(old.logic.shown.value).toEqual({ kind: "days", days: [] });
  expect(old.logic.earlier.value).toBe("offered");
});

test.each([14, 100])("SCREEN-103 the end of a page cuts the only hidden day, %i days ago", async (hidden) => {
  const { logic, core } = await days([...times(49, 1), ...times(2, hidden)]);
  expect(daysShown(logic.shown.value)).toEqual([49]);
  expect(logic.earlier.value).toBe("offered");
  expect(core.asked).toEqual([1]);

  logic.showEarlier();
  expect(logic.earlier.value).toBe("awaited");
  await settled();

  expect(daysShown(logic.shown.value)).toEqual([49, 2]);
  expect(logic.earlier.value).toBe("none");
});

test("SCREEN-103 a full page inside the two weeks asks for the next one at once", async () => {
  const { logic, core } = await days([...times(50, 1), session(20)]);
  expect(core.asked).toEqual([1, 2]);
  expect(daysShown(logic.shown.value)).toEqual([50]);

  logic.showEarlier();

  expect(daysShown(logic.shown.value)).toEqual([50, 1]);
  expect(core.asked).toEqual([1, 2]);
  const full = await days(times(50, 1));
  expect(full.logic.earlier.value).toBe("none");
});

test("SCREEN-103 more than 50 reading sessions in two weeks all show, none twice", async () => {
  const { logic } = await days([...times(40, 1), ...times(40, 2), ...times(40, 3)]);

  expect(daysShown(logic.shown.value)).toEqual([40, 40, 40]);
});

test("SCREEN-103 a press that needs a further page keeps what shows, and tells an outage until it is answered", async () => {
  const { logic, core, scheduler } = await days([...times(49, 1), ...times(2, 40)]);
  core.goDown();

  logic.showEarlier();
  expect(logic.earlier.value).toBe("awaited");
  expect(logic.notice.value).toBeNull();
  await settled();

  expect(daysShown(logic.shown.value)).toEqual([49]);
  expect(logic.notice.value).toBe("readerReadingOffline");
  core.goUp();
  scheduler.runNext();
  await settled();
  expect(daysShown(logic.shown.value)).toEqual([49, 2]);
  expect(logic.notice.value).toBeNull();
});

test("SCREEN-103 a press while the days are asked for again is answered by that request", async () => {
  const all = [...times(48, 1), session(20), session(60)];
  const { logic, core } = await days(all);
  core.held[reader] = [session(0), ...all];
  const release = core.delay();
  const again = logic.wake();

  logic.showEarlier();
  release();
  await again;
  await settled();

  expect(datesOf(logic.shown.value)).toEqual([before(0), before(1), before(20)]);
  expect(logic.earlier.value).toBe("offered");
  expect(core.asked).toEqual([1, 1, 2]);
});

test("SCREEN-103 a reading session that is added between two requests shows once and hides no other", async () => {
  const all = [...times(49, 1), session(2), session(3)];
  const core = server({ [reader]: all });
  const release = core.delay();
  const given = ports(core);
  const api = {
    listReadingSessionsOfReader: async (id: string, page: number) => {
      const answer = core.api.listReadingSessionsOfReader(id, page);
      if (page === 1) {
        core.held[reader] = [session(0), ...all];
      }
      return answer;
    },
  };
  const logic = createReaderDays({ ...given, api, overviewNotice: signal(null) });
  release();
  await settled();

  expect(daysShown(logic.shown.value)).toEqual([49, 1, 1]);
});

test("SCREEN-103 an outage at the first request is told, unless the overview tells it", async () => {
  for (const overview of [null, "readerReadingOffline"] as const) {
    const core = server({ [reader]: [session(1)] });
    core.goDown();
    const logic = createReaderDays({ ...ports(core), overviewNotice: signal(overview) });
    await settled();

    expect(logic.shown.value).toBeNull();
    expect(logic.notice.value).toBe(overview === null ? "readerReadingOffline" : null);
  }
});

test("SCREEN-103 an answer of an earlier day is not shown before a new one", async () => {
  const { logic, core, clock } = await days([session(1)]);
  core.goDown();
  await logic.wake();
  expect(daysShown(logic.shown.value)).toEqual([1]);

  clock.advance(DAY);
  await logic.wake();

  expect(logic.shown.value).toBeNull();
  expect(logic.notice.value).toBe("readerReadingOffline");
});

test("SCREEN-103 another reader shows two weeks again, and nothing of the one before", async () => {
  const core = server({ [reader]: [session(1), session(30)], [sibling]: [session(2), session(40)] });
  const given = ports(core);
  const logic = createReaderDays({ ...given, overviewNotice: signal(null) });
  await settled();
  logic.showEarlier();
  const release = core.delay();
  await Promise.resolve();
  void logic.wake();

  given.readerId.value = sibling;
  expect(logic.shown.value).toBeNull();
  release();
  await settled();

  expect(datesOf(logic.shown.value)).toEqual([before(2)]);
});

test("SCREEN-103 nothing is asked while the screen does not show, or before the sign-in is confirmed", async () => {
  const core = server({ [reader]: [session(1)] });
  const given = ports(core);
  given.shown.value = false;
  createReaderDays({ ...given, overviewNotice: signal(null) });
  await settled();
  given.maySend.value = false;
  given.shown.value = true;
  await settled();

  expect(core.asked).toEqual([]);
});

async function ofBook(sessions: ReadingSessionOfReader[]) {
  const core = server({ [reader]: sessions });
  const given = ports(core);
  const bookId = signal<string | null>(fakeBookId(1));
  const logic = createReaderBookSessions({ ...given, bookId, booksNotice: signal(null) });
  await settled();
  return { core, logic, bookId, ...given };
}

test("SCREEN-104 the reading sessions of one book by day, with every figure that it has", async () => {
  const other = { id: fakeBookId(2), title: "The Lion", language: null as never, hasCover: false };
  const statistics = ["points", "unknown_words", "reading_speed", "understanding", "pages", "reading_minutes"].map(
    (key) => ({ key, value: 2 }),
  );
  const { logic } = await ofBook([session(1, 10, { statistics }), session(2, 10, { book: other }), session(300)]);

  expect(daysShown(logic.shown.value)).toEqual([1, 1]);
  const row = logic.shown.value?.kind === "days" ? logic.shown.value.days[0]?.sessions[0] : undefined;
  expect(row?.title).toBeNull();
  expect(row?.statistics.map(({ key }) => key)).toEqual([
    "reading_minutes",
    "pages",
    "understanding",
    "reading_speed",
    "unknown_words",
    "points",
  ]);
});

test("SCREEN-104 51 reading sessions in a book: a press shows the others", async () => {
  const { logic, core } = await ofBook([...times(49, 1), session(2), session(2)]);
  expect(daysShown(logic.shown.value)).toEqual([49]);
  expect(logic.earlier.value).toBe("offered");

  logic.showEarlier();
  expect(logic.earlier.value).toBe("awaited");
  await settled();

  expect(daysShown(logic.shown.value)).toEqual([49, 2]);
  expect(logic.earlier.value).toBe("none");
  expect(core.asked).toEqual([1, 1, 2]);
});

test("SCREEN-104 a day with more than a page is asked for until it is whole, and another book starts again", async () => {
  const { logic, core, bookId } = await ofBook(times(60, 1));
  expect(daysShown(logic.shown.value)).toEqual([60]);
  expect(core.asked).toEqual([1, 2]);

  bookId.value = fakeBookId(2);
  await settled();

  expect(logic.shown.value).toEqual({ kind: "none" });
});

test("SCREEN-104 nothing is asked while no book is chosen", async () => {
  const core = server({});
  const logic = createReaderBookSessions({ ...ports(core), bookId: signal(null), booksNotice: signal(null) });
  await settled();

  expect(core.asked).toEqual([]);
  expect(logic.shown.value).toBeNull();
});
