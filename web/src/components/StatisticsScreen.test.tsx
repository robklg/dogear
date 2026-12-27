import { screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import type { Account, ReadingSessionStatistics, Skill } from "../logic";
import { locale } from "../messages";
import { knownLanguage } from "../mock/language";
import { bookworm, choose, device, follow, fox, heading, press, startReading, type Device, type OpenApp } from "../test/app";
import { fakeBookId, settled } from "../test/fakes";

afterEach(() => {
  locale.value = "en";
});

/** A reading session on the nth day up to 10 March 2026, from 1, of the given number of them. */
function session(
  nth: number,
  of: number,
  { speed, over = {} }: { readonly speed?: number; readonly over?: Partial<ReadingSessionStatistics> } = {},
): ReadingSessionStatistics {
  const date = new Date(Date.UTC(2026, 2, 10 - (of - nth)));
  return {
    bookId: fox.id,
    day: date.toISOString().slice(0, 10),
    language: knownLanguage("en"),
    startsBook: nth === 1,
    statistics: [
      { key: "reading_minutes", value: 20 },
      ...(speed === undefined ? [] : [{ key: "reading_speed", value: speed }]),
      { key: "understanding", value: 100 },
    ],
    ...over,
  };
}

/** 40 reading sessions: the first 30 read 100 words a minute, the last 10 read 200. */
const year = Array.from({ length: 40 }, (_, nth) => session(nth + 1, 40, { speed: nth < 30 ? 100 : 200 }));

/** The days read of these reading sessions, as the core server lists them. */
function daysOf(sessions: readonly ReadingSessionStatistics[]): { day: string; minutes: number }[] {
  const minutes = new Map<string, number>();
  for (const { day, statistics } of sessions) {
    const read = statistics.find(({ key }) => key === "reading_minutes")?.value ?? 0;
    minutes.set(day, (minutes.get(day) ?? 0) + read);
  }
  return [...minutes].sort(([one], [other]) => one.localeCompare(other)).map(([day, total]) => ({ day, minutes: total }));
}

async function open(
  sessions: readonly ReadingSessionStatistics[] = year,
  goals: readonly Skill[] = ["reading_speed"],
): Promise<Device & OpenApp> {
  const account: Account = { ...bookworm, goals };
  const made = device([fox], account);
  made.server.holdSignIn(account);
  vi.spyOn(made.server, "getStatistics").mockResolvedValue({ kind: "confirmed", data: sessions });
  vi.spyOn(made.server, "listDaysRead").mockResolvedValue({ kind: "confirmed", data: daysOf(sessions) });
  const app = await made.open();
  await heading("Books");
  follow("Your progress");
  await heading("Your progress");
  await settled();
  return { ...made, ...app };
}

const sections = (): (string | null)[] => screen.queryAllByRole("heading", { level: 2 }).map((each) => each.textContent);
const main = (): string => screen.getByRole("main").textContent;
const section = (name: string): HTMLElement => {
  const found = screen.getByRole("heading", { level: 2, name }).closest("section");
  if (found === null) {
    throw new Error(`There is no section ${name}.`);
  }
  return found;
};
const images = (): (string | null)[] => screen.queryAllByRole("img").map((each) => each.getAttribute("aria-label"));

test("SCREEN-063 the link in the app bar opens the statistics screen, and Back returns", async () => {
  const made = await open();
  expect(screen.getByRole("link", { name: "Your progress" }).getAttribute("aria-current")).toBe("page");
  expect(made.history.entry().path).toBe("/statistics");

  press("Back");

  await heading("Books");
  expect(screen.getByRole("link", { name: "Your progress" }).getAttribute("aria-current")).toBeNull();
});

test("SCREEN-063 the path opens the screen after a reload", async () => {
  const made = await open();
  made.close();

  await made.open();

  await heading("Your progress");
});

test("SCREEN-063 a parent has the link", async () => {
  const account: Account = { ...bookworm, role: "parent" };
  const made = device([fox], account);
  made.server.holdSignIn(account);
  await made.open();
  await heading("Books");

  expect(screen.getByRole("link", { name: "Your progress" })).toBeDefined();
});

test("SCREEN-063 no link while a reading session is on the screen", async () => {
  const made = device();
  made.server.holdSignIn(bookworm);
  await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: `Open ${fox.title}` });

  await startReading();

  expect(screen.queryByRole("link", { name: "Your progress" })).toBeNull();
});

test("SCREEN-063 no link in the onboarding and none on the sign-in screen", async () => {
  const account: Account = { ...bookworm, goals: [] };
  const onboarding = device([fox], account);
  onboarding.server.holdSignIn(account);
  const app = await onboarding.open();
  await waitFor(() => {
    expect(app.logic.view.screen.value).toBe("onboarding");
  });
  expect(screen.queryByRole("link", { name: "Your progress" })).toBeNull();
  app.close();

  await device().open();
  await heading("Sign in");
  expect(screen.queryByRole("link", { name: "Your progress" })).toBeNull();
});

test("SCREEN-064 the graph of a goal stands before the weeks, and the others after them", async () => {
  await open(year, ["reading_speed"]);

  expect(sections()).toEqual(["Reading speed", "Your weeks", "Questions between the lines", "Books that you started"]);
});

test("SCREEN-064 without a goal that has a graph the weeks come first", async () => {
  // A goal that this version of the app does not know has no graph.
  await open(year, ["spelling" as Skill]);

  expect(sections()).toEqual(["Your weeks", "Questions between the lines", "Reading speed", "Books that you started"]);
});

test("SCREEN-064 the order follows a changed goal", async () => {
  const made = await open(year, ["reading_speed"]);
  made.close();
  await made.server.setGoals(["comprehension"]);

  await made.open();
  await heading("Your progress");

  await waitFor(() => {
    expect(sections()).toEqual(["Questions between the lines", "Your weeks", "Reading speed", "Books that you started"]);
  });
});

test("SCREEN-065 the days read and the reading time of this week and of each week show", async () => {
  await open(year, ["vocabulary"]);

  const weeks = section("Your weeks");

  // From Monday 9 March: the 9th and the 10th.
  expect(within(weeks).getAllByRole("term").map((term) => term.textContent)).toEqual(["days read", "reading time"]);
  expect(within(weeks).getAllByRole("definition").map((value) => value.textContent)).toEqual(["2", "40 min"]);
  expect(within(weeks).getAllByRole("img")).toHaveLength(2);
});

test("SCREEN-065 a week without reading shows zero", async () => {
  await open([session(1, 30)]);

  expect(within(section("Your weeks")).getAllByRole("definition").map((value) => value.textContent)).toEqual([
    "0",
    "0 min",
  ]);
});

test("SCREEN-066 the understanding stands under the reading speed in one section", async () => {
  await open();

  const [speed, understanding] = within(section("Reading speed")).getAllByRole("img");

  expect(speed?.getAttribute("aria-label")).toMatch(/^Reading speed,/);
  expect(understanding?.getAttribute("aria-label")).toMatch(/^understanding,/);
});

test("SCREEN-067 a start of a book has a mark and a line in the list", async () => {
  const sessions = [
    ...year,
    session(40, 40, { speed: 200, over: { bookId: fakeBookId(9), startsBook: true } }),
  ];

  await open(sessions);

  expect(within(section("Books that you started")).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "The Fox and the Crow, January 30",
    "A book, March 10",
  ]);
  const [speed] = within(section("Reading speed")).getAllByRole("img");
  expect(speed?.querySelectorAll(".graph-mark")).toHaveLength(2);
});

test("SCREEN-068 each panel says whether it changed, or how many reading sessions it needs", async () => {
  const sessions = Array.from({ length: 25 }, (_, nth) => session(nth + 1, 25, nth < 8 ? { speed: 100 } : {}));

  await open(sessions);

  const speed = section("Reading speed");
  expect(speed.textContent).toContain(
    "With 20 reading sessions that count, this line can show whether something changes. It has 8.",
  );
  expect(speed.textContent).toContain("No clear change.");
  expect(section("Questions between the lines").textContent).toContain(
    "This line starts at 5 reading sessions that count. It has 0.",
  );
});

test("SCREEN-068 a clear change is named", async () => {
  await open();

  expect(section("Reading speed").textContent).toContain("You read faster than at the start of this line.");
});

test("SCREEN-069 with two book languages the reader chooses that of the skill graphs", async () => {
  const dutch = Array.from({ length: 5 }, (_, nth) =>
    session(36 + nth, 40, { speed: 50, over: { language: knownLanguage("nl"), startsBook: false } }),
  );
  await open([...year, ...dutch].sort((one, other) => one.day.localeCompare(other.day)));
  const group = screen.getByRole("group", { name: "Language of the books" });
  const weeks = section("Your weeks").textContent;
  expect(within(group).getByRole("button", { name: "Dutch" }).getAttribute("aria-pressed")).toBe("true");
  expect(section("Reading speed").textContent).toContain("It has 5.");

  press("English");

  expect(section("Reading speed").textContent).toContain("You read faster");
  expect(section("Your weeks").textContent).toBe(weeks);
});

test("SCREEN-069 with one language there is nothing to choose", async () => {
  await open();

  expect(screen.queryByRole("group", { name: "Language of the books" })).toBeNull();
});

test.each([
  ["en", /^Reading speed, from .+ to .+: 100 at the start, 133 at the end\.$/, /^Days read in each week, /],
  ["nl", /^Leessnelheid, van .+ tot .+: 100 aan het begin, 133 aan het eind\.$/, /^Leesdagen per week, /],
] as const)("SCREEN-070 each graph has a name in %s", async (language, speed, days) => {
  await open();

  locale.value = language;

  await waitFor(() => {
    expect(screen.getByRole("img", { name: speed })).toBeDefined();
  });
  expect(screen.getByRole("img", { name: days })).toBeDefined();
  expect(images()).toHaveLength(4);
});

test.each([
  ["before the first reading session", []],
  ["with only reading sessions from before the year", [session(1, 1, { over: { day: "2025-03-01" } })]],
] as const)("SCREEN-071 %s there is one sentence and no graph", async (_, sessions) => {
  await open(sessions);

  expect(main()).toContain("Read a book, and here you see how your reading goes.");
  expect(images()).toEqual([]);
  expect(sections()).toEqual([]);
  expect(screen.queryByLabelText("Average over")).toBeNull();
});

test("SCREEN-071 the screen says that the graphs are awaited, and that the core server is out of reach", async () => {
  const made = device();
  made.server.holdSignIn(bookworm);
  const asked = vi.spyOn(made.server, "getStatistics").mockReturnValue(new Promise(() => undefined));
  const app = await made.open();
  await heading("Books");
  follow("Your progress");
  await heading("Your progress");
  expect(main()).toContain("Your graphs are on their way…");

  asked.mockResolvedValue({ kind: "unreachable" });
  app.close();
  await made.open();
  await heading("Your progress");

  await waitFor(() => {
    expect(main()).toContain("You can see your graphs when the app reaches its server again.");
  });
});

test("SCREEN-071 the graphs stay when a later request fails", async () => {
  const made = await open();
  vi.mocked(made.server.getStatistics).mockResolvedValue({ kind: "unreachable" });

  await made.logic.statisticsOverTime.wake();
  await settled();

  expect(sections()).toContain("Reading speed");
});

test("DEVICE-018 another number of the average gives another line, and stays after a reload", async () => {
  const made = await open();
  expect(screen.getByRole("img", { name: /^Reading speed,/ }).getAttribute("aria-label")).toContain("133 at the end");

  choose("Average over", "10 reading sessions");

  expect(screen.getByRole("img", { name: /^Reading speed,/ }).getAttribute("aria-label")).toContain("200 at the end");
  made.close();

  await made.open();
  await heading("Your progress");
  await settled();

  expect(screen.getByLabelText<HTMLSelectElement>("Average over").value).toBe("10");
  expect(screen.getByRole("img", { name: /^Reading speed,/ }).getAttribute("aria-label")).toContain("200 at the end");
});
