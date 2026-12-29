// What a parent is told of a reader, and that the reader is told so: the screen of a reader, their graphs and the
// account screen.
import { render, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { shownOverTime, wordingAbout, type ReadingSessionStatistics } from "../logic";
import { fill, locale, messages } from "../messages";
import { knownLanguage } from "../mock/language";
import { device, follow, heading } from "../test/app";
import { fakeBookId, type FakeCoreServer } from "../test/fakes";
import { child, read, storyteller } from "../test/reader";
import { OverTime } from "./StatisticsScreen";

afterEach(() => {
  locale.value = "en";
});

/** A device of the parent, on which a reader has read, on the books screen. */
async function openAsParent(reading: (server: FakeCoreServer) => Promise<unknown> = async () => Promise.resolve()) {
  const made = device([], storyteller);
  made.server.holdSignIn(child);
  await reading(made.server);
  made.server.holdSignIn(storyteller);
  const app = await made.open();
  await heading("Books");
  return { ...made, ...app };
}

async function openReader(reading?: (server: FakeCoreServer) => Promise<unknown>) {
  const made = await openAsParent(reading);
  follow("The household");
  await heading("The household");
  follow("Bookworm Reader");
  await heading("Bookworm");
  return made;
}

const haveRead = async (server: FakeCoreServer): Promise<void> => {
  await read(server, child, { day: "2026-03-13", scanned: true });
  await read(server, child, { day: "2026-03-14", scanned: true });
};

/** Once the screen says this. */
async function told(text: string): Promise<HTMLElement> {
  const main = screen.getByRole("main");
  await waitFor(() => {
    expect(main.textContent).toContain(text);
  });
  return main;
}

test("SCREEN-100 the screen of a reader shows the way to the settings, the overview and the way to the graphs", async () => {
  await openReader(haveRead);

  const main = await told("Read for 20 minutes today.");
  expect(main.textContent).toContain("Reading streak: 2 days.");
  expect(within(main).getByRole("heading", { level: 2, name: "This week" })).toBeDefined();
  expect(main.textContent).toContain("The Fox and the Crow");
  expect(main.textContent).toContain("Aesop");
  expect(main.textContent).toContain("At page 12 of 48.");
  expect(main.querySelector(".cover-title")?.textContent).toBe("The Fox and the Crow");
  const links = within(main).getAllByRole("link");
  expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["View or edit settings", "/household/reader/settings"],
    ["See the books", "/household/reader/books"],
    ["See the graphs", "/household/reader/graphs"],
    ["The Fox and the Crow", "/household/reader/session"],
    ["The Fox and the Crow", "/household/reader/session"],
  ]);
  expect(main.textContent.indexOf("View or edit settings")).toBeLessThan(main.textContent.indexOf("Read for"));
});

test("SCREEN-100 a reader without a reading session has one line and no statistics", async () => {
  await openReader();

  const main = await told("No reading saved yet.");
  expect(main.querySelector(".statistics")).toBeNull();
  expect(within(main).queryByRole("heading", { level: 2 })).toBeNull();
});

test("SCREEN-100 opened offline, the screen of a reader says once that it is out of reach", async () => {
  const made = await openReader(haveRead);
  await told("Read for 20 minutes today.");
  made.close();
  made.server.goDown();

  await made.open();
  await heading("Reader");

  await told(messages.value.householdUnreachable);
  const main = screen.getByRole("main");
  const notices = [...within(main).queryAllByRole("status"), ...within(main).queryAllByRole("alert")];
  expect(notices.map((notice) => notice.textContent).filter((text) => text !== "")).toEqual([
    messages.value.householdUnreachable,
  ]);
  expect(within(main).queryByRole("link")).toBeNull();
});

test("SCREEN-101 the graphs of a reader are one step from their screen, with no way to the collection", async () => {
  await openReader(haveRead);
  await told("Read for 20 minutes today.");

  follow("See the graphs");
  await heading("Graphs of Bookworm");
  await screen.findByRole("heading", { level: 2, name: "The weeks" });

  expect(within(screen.getByRole("main")).queryByRole("link")).toBeNull();
});

function session(day: string, speed: number, words: number): ReadingSessionStatistics {
  return {
    bookId: fakeBookId(1),
    day,
    language: knownLanguage("en"),
    startsBook: false,
    statistics: [
      { key: "reading_minutes", value: 20 },
      { key: "reading_speed", value: speed },
      { key: "understanding", value: speed / 2 },
      { key: "right_inferential_answers", value: speed / 2 },
      { key: "words_learned", value: words },
    ],
  };
}

/** Twenty-four days of reading, the second half faster than the first, or slower. */
function history(first: number, then: number): readonly ReadingSessionStatistics[] {
  return Array.from({ length: 24 }, (_, place) =>
    session(`2026-02-${String(place + 1).padStart(2, "0")}`, place < 12 ? first : then, place),
  );
}

const TO_YOU = { en: /\b(you|your|yours)\b/i, nl: /\b(je|jij|jou|jouw|jullie)\b/i };

test.each(["en", "nl"] as const)("SCREEN-101 no text of the graphs speaks to the parent as the reader (%s)", (language) => {
  locale.value = language;
  const goal = messages.value.skillComprehension;
  let text = "";
  for (const sessions of [history(100, 180), history(180, 100), history(100, 100).slice(0, 6)]) {
    const shown = shownOverTime({
      sessions,
      days: sessions.map(({ day }) => ({ day, minutes: 20 })),
      goals: [],
      language: null,
      count: 10,
      today: "2026-03-14",
      locale: language,
      titleOf: () => "The Fox and the Crow",
      wording: wordingAbout("Bookworm"),
    });
    expect(shown).not.toBeNull();
    if (shown === null) {
      continue;
    }
    const { container, unmount } = render(
      <OverTime shown={shown} chooseLanguage={() => undefined} chooseAverage={() => undefined} />,
    );
    const names = Array.from(container.querySelectorAll("[aria-label]"), (each) => each.getAttribute("aria-label"));
    text += ` ${container.textContent} ${names.join(" ")}`;
    unmount();
  }

  // The goal in a hint is a name.
  expect(text.replaceAll(goal, "")).not.toMatch(TO_YOU[language]);
  expect(text).toContain(fill(messages.value.readerChangeSpeedUp, { reader: "Bookworm" }));
  expect(text).toContain(fill(messages.value.readerChangeSpeedDown, { reader: "Bookworm" }));
});

test("SCREEN-102 a reader is told on the account screen that a parent can see their reading, also in Dutch", async () => {
  const made = device();
  made.server.holdSignIn({ ...child, name: "Bookworm" });
  await made.open();
  await heading("Books");
  follow("Your account");
  await heading("Your account");

  await told("A parent in your household can see how much and how well you read, and your summaries and answers.");
  locale.value = "nl";
  await told(
    "Een ouder in je huishouden kan zien hoeveel en hoe goed je leest, en ook je samenvattingen en antwoorden.",
  );
});

test("SCREEN-102 the note shows before the sign-in is confirmed, and not for a parent", async () => {
  const parent = await openAsParent();
  follow("Your account");
  await heading("Your account");
  expect(screen.getByRole("main").textContent).not.toContain("A parent in your household");
  parent.close();

  const made = device();
  made.server.holdSignIn(child);
  // The device remembers the reader, and the core server does not answer.
  const first = await made.open();
  await heading("Books");
  first.close();
  made.server.goDown();
  await made.open();
  follow("Your account");
  await heading("Your account");

  await told("A parent in your household can see how much and how well you read, and your summaries and answers.");
});
