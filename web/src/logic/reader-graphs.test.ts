import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeBookId, fakeClock, fakeScheduler, fakeStorage, settled, type FakeCoreServer } from "../test/fakes";
import { child, householdServer, read, sibling, storyteller } from "../test/reader";
import { createAverageChoice } from "./average-choice";
import { createReaderGraphs } from "./reader-graphs";

function made(server: FakeCoreServer, storage = fakeStorage()) {
  const readerId = signal<string | null>(child.id);
  const shown = signal(false);
  const accountId = signal<string | null>(storyteller.id);
  const clock = fakeClock();
  let down = false;
  const graphs = createReaderGraphs({
    api: {
      getReadingOfReader: async (id) => (down ? { kind: "unreachable" } : server.getReadingOfReader(id)),
      getStatisticsOfReader: async (id) => (down ? { kind: "unreachable" } : server.getStatisticsOfReader(id)),
    },
    scheduler: fakeScheduler(),
    accountId,
    readerId,
    shown,
    maySend: signal(true),
    unanswered: signal(false),
    clock,
    onNotSignedIn: () => undefined,
    name: signal("Bookworm"),
    average: createAverageChoice({ storage, accountId }),
  });
  const open = async (): Promise<void> => {
    await server.signIn({ name: storyteller.name, password: "correct horse battery staple" });
    shown.value = true;
    await settled();
  };
  return {
    graphs,
    clock,
    open,
    readerId,
    storage,
    goDown: () => {
      down = true;
    },
  };
}

async function withHistory(): Promise<FakeCoreServer> {
  const server = householdServer();
  await read(server, child, { day: "2026-03-02", language: "nl", title: "De vos en de kraai" });
  await read(server, child, { day: "2026-03-10" });
  return server;
}

test("SCREEN-101 the weeks stand before every graph", async () => {
  const { graphs, open } = made(await withHistory());
  await open();

  const shown = graphs.shown.value;
  expect(shown?.front).toEqual([]);
  expect(shown?.weeksTitle).toEqual({ message: "readerWeeksTitle", values: { reader: "Bookworm" } });
  expect(shown?.others.map(({ skill }) => skill)).toContain("reading_speed");
  expect(shown?.others.find(({ skill }) => skill === "reading_speed")?.lines.map(({ key }) => key)).toEqual([
    "reading_speed",
    "understanding",
  ]);
  expect(shown?.languages.map(({ code, chosen }) => [code, chosen])).toEqual([
    ["nl", false],
    ["en", true],
  ]);
  expect(shown?.average).toEqual({ message: "readerGraphAverage", values: { count: "30", reader: "Bookworm" } });
});

test("SCREEN-101 a mark names the title from the answer, of a book that the parent does not have", async () => {
  const sessions = Array.from({ length: 5 }, (_, place) => ({
    bookId: fakeBookId(7),
    day: `2026-03-0${String(place + 1)}`,
    language: knownLanguage("en"),
    startsBook: place === 0,
    statistics: [{ key: "reading_speed" as const, value: 100 }],
  }));
  const titles = new Map([[fakeBookId(7), "The Hare and the Tortoise"]]);
  const server = householdServer();
  const { graphs, open } = made({
    ...server,
    getStatisticsOfReader: async () => Promise.resolve({ kind: "confirmed", data: { sessions, titles } }),
  });
  await open();

  expect(graphs.shown.value?.books.map(({ values }) => values["title"])).toEqual(["The Hare and the Tortoise"]);
});

test("SCREEN-101 the chosen language ends with another reader, and the average is kept", async () => {
  const server = await withHistory();
  await read(server, sibling, { day: "2026-03-02", language: "nl", title: "De vos en de kraai" });
  await read(server, sibling, { day: "2026-03-10" });
  const { graphs, open, readerId, storage } = made(server);
  await open();

  graphs.chooseLanguage(knownLanguage("nl"));
  graphs.chooseAverage("10");
  expect(graphs.shown.value?.languages.find(({ chosen }) => chosen)?.code).toBe("nl");

  readerId.value = sibling.id;
  await settled();
  expect(graphs.shown.value?.languages.find(({ chosen }) => chosen)?.code).toBe("en");
  expect(graphs.shown.value?.averageOver).toBe(10);
  expect(made(server, storage).storage.getItem(`dogear.averageOver.${storyteller.id}`)).toBe("10");
});

test("SCREEN-101 only unfinished reading sessions show the weeks and no graph", async () => {
  const server = householdServer();
  await read(server, child, { day: "2026-03-10", unfinished: true });
  const { graphs, open } = made(server);
  await open();

  expect(graphs.shown.value?.others).toEqual([]);
  expect(graphs.shown.value?.weeks.now.map(({ value }) => value)).toEqual(["1", "20 min"]);
});

test("SCREEN-101 no reading in 52 weeks, loading and an outage each have their line", async () => {
  const server = householdServer();
  await read(server, child, { day: "2024-01-02" });
  const empty = made(server);
  expect(empty.graphs.notice.value).toBe("readerReadingAwaited");
  await empty.open();
  expect(empty.graphs.shown.value).toBeNull();
  expect(empty.graphs.notice.value).toBe("readerGraphsEmpty");

  const out = made(server);
  out.goDown();
  await out.open();
  expect(out.graphs.notice.value).toBe("readerReadingOffline");
});

test("SCREEN-101 an answer of an earlier day is not told as the weeks of today", async () => {
  const { graphs, clock, open, goDown } = made(await withHistory());
  await open();
  expect(graphs.shown.value).not.toBeNull();

  goDown();
  // From Saturday to Monday, the start of another week.
  clock.advance(2 * 24 * 60 * 60 * 1000);
  await graphs.wake();

  expect(graphs.shown.value).toBeNull();
  expect(graphs.notice.value).toBe("readerReadingOffline");
});
