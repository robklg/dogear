import { screen, waitFor } from "@testing-library/preact";
import { expect, test, vi } from "vitest";

import type { Challenge, WordQuestion } from "../logic";
import { settled } from "../test/fakes";
import {
  bookworm,
  device,
  enter,
  fox,
  heading,
  openBook,
  press,
  said,
  startReading,
  stopReading,
} from "../test/app";

const speed: Challenge = {
  id: "00000000-0000-4000-8000-0000000000c1",
  kind: "reading_speed",
  state: "offered",
  points: 30,
  target: 115,
  usual: 100,
  lastDay: "2026-03-20",
  bookId: fox.id,
};
const week: Challenge = {
  id: "00000000-0000-4000-8000-0000000000c2",
  kind: "weekly_reading_time",
  state: "offered",
  points: 40,
  target: 125,
  usual: 100,
  lastDay: "2026-03-20",
};

function question(nth: number, word: string): WordQuestion {
  return {
    id: `00000000-0000-4000-8000-0000000000e${String(nth)}`,
    text: `What does “${word}” mean here?`,
    options: ["Sitting high", "Thirsty", "Loud"],
    rightOption: 0,
    quote: `The crow knew the word “${word}” well.`,
    askedAgain: true,
    word,
    explanation: `What “${word}” means.`,
    bookId: fox.id,
  };
}

const words: Challenge = {
  id: "00000000-0000-4000-8000-0000000000c3",
  kind: "earlier_words",
  state: "accepted",
  points: 15,
  target: 2,
  lastDay: "2026-03-20",
  questions: [question(1, "perched"), question(2, "morsel")],
};

async function opened(challenge: Challenge) {
  const made = device();
  made.server.holdSignIn(bookworm);
  made.server.offerChallenge(bookworm, challenge);
  const app = await made.open();
  await heading("Books");
  await screen.findByRole("button", { name: `Open ${fox.title}` });
  await settled();
  return { ...made, ...app };
}

function main(): string {
  return screen.getByRole("main").textContent;
}

async function toChallenge(line: string, title: string = line): Promise<void> {
  press(line);
  await heading(title);
}

const answers = ["I'll do it", "Ask me another day", "Skip this one"];

test("SCREEN-077 an offer shows what it asks and three answers", async () => {
  await opened(speed);
  await toChallenge("A challenge for you");

  for (const text of [
    "Read The Fox and the Crow once at 115 words a minute.",
    "100",
    "words a minute",
    "It earns 30 dog-ears.",
    "up to and including March 20",
    "You lose nothing if you skip it",
  ]) {
    expect(main()).toContain(text);
  }
  for (const name of answers) {
    expect(screen.getByRole("button", { name })).toBeTruthy();
  }
});

test("SCREEN-077 on the last day of an offer no postponement is offered", async () => {
  await opened({ ...week, lastDay: "2026-03-14" });
  await toChallenge("A challenge for you");

  expect(main()).toContain("Today is the last day to say yes.");
  expect(screen.queryByRole("button", { name: "Ask me another day" })).toBeNull();
  expect(screen.getByRole("button", { name: "Skip this one" })).toBeTruthy();
});

test.each([
  ["I'll do it", "accepted"],
  ["Ask me another day", "postponed"],
  ["Skip this one", "skipped"],
])("SCREEN-077 %s sends %s with the moment", async (name, choice) => {
  const made = await opened(week);
  const sent = vi.spyOn(made.server, "answerChallenge");
  await toChallenge("A challenge for you");

  press(name);
  await settled();

  expect(sent).toHaveBeenCalledWith(week.id, { choice, answeredAt: "2026-03-14T16:00:00.000Z" });
});

test("SCREEN-078 the books screen leads to the challenge, beside one primary action", async () => {
  await opened(week);

  expect(screen.getByRole("button", { name: "A challenge for you" }).className).toBe("text");
  expect(screen.getByRole("main").querySelectorAll("button.primary")).toHaveLength(1);

  await toChallenge("A challenge for you");
  press("Skip this one");
  await heading("Books");

  expect(main()).not.toContain("challenge");
});

test("DEVICE-021 an answer that is not stored says so, and the offer stays", async () => {
  const made = await opened(week);
  await toChallenge("A challenge for you");
  made.server.goDown();

  press("I'll do it");

  await waitFor(() => {
    expect(said().alerts).toEqual(["Your answer was not saved. Try again when there is a connection."]);
  });
  for (const name of answers) {
    expect(screen.getByRole("button", { name })).toBeTruthy();
  }
});

test("SCREEN-079 SCREEN-081 the book screen names a speed above the action to start, and reading shows nothing", async () => {
  await opened({ ...speed, state: "accepted" });
  await openBook();

  const line = screen
    .getAllByRole("paragraph")
    .find((paragraph) => paragraph.textContent.startsWith("Your challenge: 115 words a minute."));
  expect(line?.textContent).toContain("photos of the pages and 2 of the 3 questions");
  const start = screen.getByRole("button", { name: `Start reading ${fox.title}` });
  expect(start.parentElement?.contains(line ?? null)).toBe(true);
  expect((line?.compareDocumentPosition(start) ?? 0) & Node.DOCUMENT_POSITION_FOLLOWING).not.toBe(0);

  press(`Start reading ${fox.title}`);
  await heading("You are reading");

  expect(main()).not.toContain("challenge");
});

test("SCREEN-079 with several unfinished reading sessions the speed is named above starting a new one", async () => {
  const made = await opened({ ...speed, state: "accepted" });
  for (const id of ["00000000-0000-4000-8000-0000000000f1", "00000000-0000-4000-8000-0000000000f2"]) {
    await made.server.startReadingSession(id, { bookId: fox.id, startedAt: "2026-03-14T15:00:00.000Z" });
  }
  await made.logic.wake();
  press(`Open ${fox.title}, with an unfinished reading session`);
  await heading(fox.title);
  const start = await screen.findByRole("button", { name: "Start a new one" });

  const lines = screen
    .getAllByRole("paragraph")
    .filter((paragraph) => paragraph.textContent.startsWith("Your challenge: 115 words a minute."));

  expect(lines).toHaveLength(1);
  expect((lines[0]?.compareDocumentPosition(start) ?? 0) & Node.DOCUMENT_POSITION_FOLLOWING).not.toBe(0);
});

test("SCREEN-081 the run of a speed says how it counts, and leads to the book", async () => {
  await opened({ ...speed, state: "accepted", progress: 108 });
  await toChallenge("Your challenge");

  expect(main()).toContain("at least 2 of the 3 questions about the story right");
  expect(main()).toContain("108 of 115 words a minute");

  press("Go to the book");

  await heading(fox.title);
});

test("SCREEN-080 the submitted screen shows how far the challenge is, without a reproach", async () => {
  const made = await opened({ ...week, state: "accepted", progress: 60, lastDay: "2026-03-14" });
  await startReading();
  made.clock.advance(20 * 60_000);
  await stopReading();
  enter("Say in your own words what happened.", "A fox outwits a crow.");
  press("Hand in");
  await heading("Well done!");

  await waitFor(() => {
    expect(main()).toContain("Your challenge: 60 of 125 minutes.");
  });
  expect(main()).not.toMatch(/only|left|miss|fail|too late/i);
});

test("SCREEN-082 a check asks one question, explains it after the answer and counts at the end", async () => {
  await opened(words);
  await toChallenge("Your challenge");

  expect(main()).toContain("Question 1 of 2");
  expect(main()).not.toContain("What “perched” means.");

  press("Thirsty");
  await waitFor(() => {
    expect(main()).toContain("What “perched” means.");
  });
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("Question 2 of 2");
  });
  press("Sitting high");
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Next" })).toBeTruthy();
  });
  press("Next");

  await waitFor(() => {
    expect(main()).toContain("You knew 1 of 2 words. The others come back another time.");
  });
});

test("SCREEN-073 SCREEN-082 an answered question of a check shows the word with its explanation below it", async () => {
  await opened(words);
  await toChallenge("Your challenge");
  expect(screen.queryByRole("term")).toBeNull();

  press("Thirsty");

  await waitFor(() => {
    expect(screen.getByRole("term").textContent).toBe("perched");
  });
  expect(screen.getByRole("term").getAttribute("lang")).toBe("en");
  expect(screen.getByRole("definition").textContent).toBe("What “perched” means.");
  expect(main()).not.toContain("means:");
});

test("SCREEN-095 an answered question of a check about a word that no page holds says that its meaning is general", async () => {
  await opened({ ...words, questions: [{ ...question(1, "perched"), quote: "" }] });
  await toChallenge("Your challenge");
  const line = "The app did not find this word on your pages. This is its general meaning.";
  expect(main()).not.toContain(line);

  press("Thirsty");

  await waitFor(() => {
    expect(main()).toContain(line);
  });
  expect(screen.getByRole("main").querySelector("blockquote")).toBeNull();
  expect(main()).not.toContain("The book says");
});

test("SCREEN-082 DEVICE-021 an answer that is stored after the run shows, and so does the count", async () => {
  const made = await opened({ ...words, lastDay: "2026-03-14" });
  await toChallenge("Your challenge");
  press("Thirsty");
  await waitFor(() => {
    expect(main()).toContain("What “perched” means.");
  });
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("Question 2 of 2");
  });
  made.clock.advance(24 * 60 * 60_000);

  press("Sitting high");

  await waitFor(() => {
    expect(main()).toContain("What “morsel” means.");
  });
  press("Next");
  await waitFor(() => {
    expect(main()).toContain("You knew 1 of 2 words. The others come back another time.");
  });
  press("Back");
  await heading("Books");
  expect(main()).not.toContain("challenge");
});

test("SCREEN-077 without a challenge the screen says that there is none, and leads back", async () => {
  const made = device();
  made.server.holdSignIn(bookworm);
  made.history.visit("/challenge");
  await made.open();
  await heading("Challenge");

  await waitFor(() => {
    expect(main()).toContain("There is no challenge now.");
  });
  press("Back");

  await heading("Books");
});
