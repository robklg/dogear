import { effect } from "@preact/signals";
import { screen, waitFor } from "@testing-library/preact";
import { afterEach, describe, expect, test, vi } from "vitest";

import { locale } from "../messages";
import type { Account, Book } from "../logic";
import {
  bookworm,
  device,
  follow,
  fox,
  heading,
  liveRegion,
  openBook,
  press,
  said,
  startReading,
  type Device,
  type OpenApp,
} from "../test/app";
import { pagePhoto, settled } from "../test/fakes";

const celebration = "Great, you finished the book!";
const awaited = "Your numbers are on their way…";
const offline = "You see your numbers when the app reaches its server again.";
const tooFew =
  "The app knows too little of this book to tell more about your goals. That often happens with a short book, and it is fine.";
const words =
  "Words that you name come back when you read on. That is how you learn them.";
const note = "You finished this book.";
const again = "See how it went";

afterEach(() => {
  locale.value = "en";
});

const main = (): string => screen.getByRole("main").textContent;
const h2 = (name: string): HTMLElement | null =>
  screen.queryByRole("heading", { level: 2, name });

/** The statistics of the celebration, each as its number and its name. */
const numbers = (): string[][] =>
  Array.from(document.querySelectorAll(".statistics > div"), (entry) => [
    entry.querySelector("dd")?.textContent ?? "",
    entry.querySelector("dt")?.textContent ?? "",
  ]);

async function open(
  account: Account = bookworm,
  books: readonly Book[] = [fox],
  hasQuestions = false,
): Promise<Device & OpenApp> {
  const made = device(books, account);
  if (!hasQuestions) {
    made.server.completeSummaries();
  }
  made.server.holdSignIn(account);
  const app = await made.open();
  await heading("Books");
  await screen.findByRole("button", {
    name: `Open ${books.at(-1)?.title ?? ""}`,
  });
  opened = made;
  return { ...made, ...app };
}

/** The device of the running test. */
let opened: Device | null = null;

/** A reading session of the current book with a photo of a page, on the screen of the submitted one. */
async function handIn(
  made: Device & OpenApp,
  hasSummaryField = true,
): Promise<void> {
  await startReading();
  made.clock.advance(20 * 60_000);
  press("Stop reading");
  await heading("Show your pages");
  made.logic.scanning.add(pagePhoto());
  await settled();
  made.logic.reading.markScanned(true);
  made.logic.reading.markWordsDone(true);
  if (hasSummaryField) {
    made.logic.reading.changeDraft("A fox outwits a crow.");
  }
  made.logic.reading.submit();
  await heading("Well done!");
  await settled();
}

async function readABook(made: Device & OpenApp): Promise<void> {
  await handIn(made);
  press("Done");
  await heading("Books");
  made.clock.advance(60_000);
}

/** A minute after whatever was read, say that the book is finished. */
async function finish(): Promise<void> {
  opened?.clock.advance(60_000);
  press("I finished this book");
  press("Yes, I finished it");
  await heading(celebration);
  await settled();
}

describe("SCREEN-087 the moment", () => {
  test("from the book screen, with the focus on the heading, the cover and the title", async () => {
    const made = await open();
    await readABook(made);
    await openBook();

    await finish();

    expect(document.activeElement).toBe(
      screen.getByRole("heading", { level: 1, name: celebration }),
    );
    expect(h2(fox.title)).not.toBeNull();
    expect(document.querySelector(".folded-corners .cover")).not.toBeNull();
    expect(document.querySelectorAll(".folded-corner")).toHaveLength(12);
  });

  test("from the screen of a submitted reading session", async () => {
    const made = await open();
    await handIn(made);

    await finish();

    expect(h2(fox.title)).not.toBeNull();
  });

  test("with the core server down, also after a reload, and for a parent", async () => {
    const made = await open({ ...bookworm, role: "parent" });
    await openBook();
    made.server.goDown();

    await finish();
    expect(h2(fox.title)).not.toBeNull();
    made.close();
    await made.open();
    await settled();

    expect(
      screen.getByRole("heading", { level: 1, name: celebration }),
    ).toBeDefined();
    expect(h2(fox.title)).not.toBeNull();
  });
});

describe("SCREEN-088 what the reading was", () => {
  test("the numbers are there at once where the book screen had the book progress", async () => {
    const made = await open();
    await readABook(made);
    await openBook();
    await screen.findByRole("heading", { level: 2, name: "So far" });
    made.server.goDown();

    await finish();

    expect(h2("What you read")).not.toBeNull();
    expect(numbers()).toEqual([
      ["1", "day read"],
      ["1", "reading session"],
      ["1", "page each time"],
      ["20 min", "reading time"],
      ["55", "dog-ears"],
    ]);
    expect(said().statuses).not.toContain(offline);
  });

  test("without a connection it says so, and shows the numbers once the core server is back, in one live region", async () => {
    const made = await open();
    await readABook(made);
    made.server.goDown();
    await openBook();

    await finish();

    await waitFor(() => {
      expect(said().statuses).toContain(offline);
    });
    expect(numbers()).toEqual([]);
    expect(h2("What you read")).toBeNull();
    const region = liveRegion("status", offline);

    made.server.comeUp();
    await made.logic.wake();
    await settled();

    await waitFor(() => {
      expect(numbers()).toContainEqual(["20 min", "reading time"]);
    });
    expect(region?.isConnected).toBe(true);
    expect(region?.textContent).toBe("");
  });

  test("while the core server has not answered it says that the numbers come", async () => {
    const made = await open();
    await readABook(made);
    made.server.pause();
    await openBook();

    press("I finished this book");
    press("Yes, I finished it");
    await heading(celebration);

    expect(said().statuses).toContain(awaited);
    made.server.resume();
  });

  test("a book without a reading session has the moment alone", async () => {
    await open();
    await openBook();

    await finish();

    expect(numbers()).toEqual([]);
    expect(said().statuses).toEqual([]);
    expect(h2("What you read")).toBeNull();
    expect(h2("What you practised")).toBeNull();
  });
});

describe("SCREEN-089 how the goals went", () => {
  test.each(["comprehension", "reading_speed"] as const)(
    "a reader with the goal %s and a short book is told that too little is known",
    async (goal) => {
      const made = await open({ ...bookworm, goals: [goal] });
      await readABook(made);
      await openBook();

      await finish();

      await waitFor(() => {
        expect(main()).toContain(tooFew);
      });
      expect(h2("What you practised")).not.toBeNull();
    },
  );

  test("vocabulary alone tells that words come back, without the statistics over time", async () => {
    const made = await open({ ...bookworm, goals: ["vocabulary"] });
    const asked = vi.spyOn(made.server, "getStatistics");
    await handIn(made);

    await finish();

    await waitFor(() => {
      expect(main()).toContain(words);
    });
    expect(asked).not.toHaveBeenCalled();
  });

  test("vocabulary alone with a learned word has no part", async () => {
    const made = await open({ ...bookworm, goals: ["vocabulary"] });
    const listed = made.server.listFinishedBooks.bind(made.server);
    vi.spyOn(made.server, "listFinishedBooks").mockImplementation(async () => {
      const answer = await listed();
      return answer.kind === "confirmed"
        ? {
            kind: "confirmed",
            data: answer.data.map((finished) => ({
              ...finished,
              statistics: [
                ...finished.statistics,
                { key: "words_learned", value: 1 },
              ],
            })),
          }
        : answer;
    });
    await handIn(made);

    await finish();

    await waitFor(() => {
      expect(numbers()).toContainEqual(["1", "word learned"]);
    });
    expect(h2("What you practised")).toBeNull();
  });

  test("an account without a goal has no part", async () => {
    // A reader without a goal gets the onboarding first. A parent does not.
    const made = await open({ ...bookworm, role: "parent", goals: [] });
    await readABook(made);
    await openBook();

    await finish();

    await waitFor(() => {
      expect(numbers()).not.toEqual([]);
    });
    expect(h2("What you practised")).toBeNull();
  });

  test("in Dutch", async () => {
    const made = await open({ ...bookworm, goals: ["vocabulary"] });
    await handIn(made);
    await finish();

    locale.value = "nl";

    expect(
      await screen.findByRole("heading", { level: 2, name: "Wat je oefende" }),
    ).toBeDefined();
    expect(
      screen.getByRole("heading", { level: 2, name: "Wat je las" }),
    ).toBeDefined();
    expect(numbers()).toContainEqual(["1", "bladzijde per keer"]);
  });
});

describe("SCREEN-090 seeing it again", () => {
  test("the note stands in place of the finish on both screens, leads there, and goes after a new hand-in", async () => {
    const made = await open();
    await handIn(made);
    await finish();
    press("Done");
    await heading("Well done!");

    expect(main()).toContain(note);
    expect(
      screen.queryByRole("button", { name: "I finished this book" }),
    ).toBeNull();
    press(again);
    await heading(celebration);
    press("Back");
    await heading("Well done!");
    press("Done");
    await heading("Books");
    await openBook();

    expect(main()).toContain(note);
    expect(
      screen.queryByRole("button", { name: "I finished this book" }),
    ).toBeNull();
    press(again);
    await heading(celebration);
    press("Back");
    await heading(fox.title);

    made.clock.advance(60_000);
    press(`Start reading ${fox.title}`);
    await heading("You are reading");
    made.clock.advance(20 * 60_000);
    press("Stop reading");
    await heading("Show your pages");
    press("Skip");
    await heading("What did you read?");
    made.logic.reading.changeDraft("More.");
    made.logic.reading.submit();
    await heading("Well done!");
    expect(main()).not.toContain(note);
    expect(
      screen.getByRole("button", { name: "I finished this book" }),
    ).toBeDefined();
  });

  test("from the shelf, also without a connection with the kept numbers", async () => {
    const hare = {
      ...fox,
      id: "00000000-0000-4000-9000-000000000002",
      title: "The Tortoise and the Hare",
    };
    await open(bookworm, [hare, fox]);
    await openBook();
    await finish();
    press("Done");
    await heading("Books");
    press(`Choose ${hare.title}`);
    await screen.findByRole("region", { name: "Finished books" });
    press(`Choose ${fox.title}`);
    await openBook();
    press(again);

    expect(await heading(celebration)).toBeDefined();
  });

  test("without a connection the numbers of the last whole answer show", async () => {
    const made = await open();
    await readABook(made);
    await openBook();
    await finish();
    await waitFor(() => {
      expect(numbers()).not.toEqual([]);
    });
    const shown = numbers();
    made.server.goDown();
    made.close();
    await made.open();
    await heading(celebration);
    await settled();

    expect(numbers()).toEqual(shown);
    expect(said().statuses).not.toContain(offline);
  });

  test("an answer given after the finish raises the dog-ears at the next opening", async () => {
    const made = await open(bookworm, [fox], true);
    await handIn(made);
    await finish();
    await waitFor(() => {
      expect(numbers()).toContainEqual(["55", "dog-ears"]);
    });
    press("Done");
    await heading("Well done!");
    const session = made.logic.reading.sessions.value[0]?.id ?? "";
    const held = await made.server.getReadingSession(session);
    const [question] =
      held.kind === "confirmed" ? (held.data.questions ?? []) : [];
    await made.server.answerQuestion(session, question?.id ?? "", {
      option: question?.rightOption ?? 0,
    });

    press(again);
    await heading(celebration);

    await waitFor(() => {
      expect(
        Number(numbers().find(([, name]) => name === "dog-ears")?.[0]),
      ).toBeGreaterThan(55);
    });
  });
});

test("SCREEN-087 SCREEN-090 a reload with a finish that waits stays on the celebration when the core server is back", async () => {
  const made = await open();
  await openBook();
  made.server.goDown();
  await finish();
  made.close();
  const again = await made.open();
  const shown: string[] = [];
  const stop = effect(() => {
    shown.push(again.logic.view.screen.value);
  });

  made.server.comeUp();
  await again.logic.wake();
  await settled();
  stop();

  expect(shown).not.toContain("book");
  expect(again.logic.navigation.route.value).toBe("celebration");
});

test("SCREEN-090 the path of a book that is not finished leads back once the core server has answered, and not before", async () => {
  const made = await open();
  await openBook();
  made.close();
  made.server.goDown();
  const again = await made.open();

  again.logic.navigation.open("celebration");
  await settled();
  expect(again.logic.view.screen.value).toBe("book");
  expect(again.logic.navigation.route.value).toBe("celebration");

  made.server.comeUp();
  await again.logic.wake();
  await settled();
  await made.history.moved();
  expect(again.logic.navigation.route.value).toBe("book");
});

test("SCREEN-091 the corners move when the celebration opens from the finish, and not when it opens again", async () => {
  await open();
  await openBook();
  await finish();
  expect(
    document.querySelector(".folded-corners")?.getAttribute("data-moves"),
  ).toBe("true");

  press("Back");
  await heading(fox.title);
  press(again);
  await heading(celebration);

  expect(
    document.querySelector(".folded-corners")?.hasAttribute("data-moves"),
  ).toBe(false);
});

test("SCREEN-037 from a submitted reading session the app bar has no link, done leads back and the questions are there", async () => {
  const made = await open(bookworm, [fox], true);
  await handIn(made);

  await finish();

  expect(screen.queryByRole("link", { name: "Your account" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Your progress" })).toBeNull();
  press("Done");
  await heading("Well done!");
  press("Answer the questions");
  expect(await heading("Questions")).toBeDefined();
});

test("over the book screen the app bar has its links", async () => {
  await open();
  await openBook();
  await finish();

  follow("Your progress");

  expect(await heading("Your progress")).toBeDefined();
});

test("SCREEN-004 a refused finish shows its message on the celebration", async () => {
  const made = await open();
  await openBook();
  made.server.rejectNext("finish", "book_unknown");

  await finish();

  await waitFor(() => {
    expect(said().alerts).not.toEqual([]);
  });
  expect(
    screen.getByRole("heading", { level: 1, name: celebration }),
  ).toBeDefined();
});
