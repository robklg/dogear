// One reading session of a reader, as a parent opens it from a row of their days or of a book.
import { fireEvent, screen, waitFor, within } from "@testing-library/preact";
import { afterEach, expect, test } from "vitest";

import { locale, messages } from "../messages";
import { QUESTIONS } from "../mock/quiz";
import { device, follow, heading, type Device, type OpenApp } from "../test/app";
import { settled, type FakeCoreServer } from "../test/fakes";
import { child, read, sibling, storyteller, type Read } from "../test/reader";

afterEach(() => {
  locale.value = "en";
});

const FOX = "The Fox and the Crow";
const TITLE = "Reading session of Bookworm";
const OPEN = /^See the reading session in /;
const AWAY = "The reading shows when the app reaches its server again.";
const unknownId = "00000000-0000-4000-8000-0000000000ff";

const main = (): HTMLElement => screen.getByRole("main");

/** Once the screen says this. */
async function told(text: string): Promise<HTMLElement> {
  await waitFor(() => {
    expect(main().textContent).toContain(text);
  });
  return main();
}

type Opened = Device & OpenApp;

/** The app of a parent on the screen of the reader, who has read. */
async function openReader(reading: (server: FakeCoreServer) => Promise<unknown>): Promise<Opened> {
  const made = device([], storyteller);
  made.server.holdSignIn(child);
  await reading(made.server);
  made.server.holdSignIn(storyteller);
  const app = await made.open();
  await heading("Books");
  follow("The household");
  await heading("The household");
  follow("Bookworm Reader");
  await heading("Bookworm");
  return { ...made, ...app };
}

async function readOne(server: FakeCoreServer, over: Partial<Read> = {}): Promise<string> {
  await read(server, child, { day: "2026-03-13", scanned: true, ...over });
  return server.received.filter(({ kind }) => kind === "start").at(-1)?.readingSessionId ?? "";
}

/** A reading session with a summary, unknown words and questions, of which the first is right and the second wrong. */
async function readWithQuestions(server: FakeCoreServer, words = ["perched", "lantern"]): Promise<string> {
  const id = await readOne(server, {
    goals: ["comprehension", "vocabulary"],
    summary: "The crow dropped the cheese.",
    words,
  });
  server.holdSignIn(child);
  await server.requestAssessment(id, { language: "en" });
  // The assessment worker of the fake answers when the reading session is read.
  await server.getReadingSession(id);
  await server.answerQuestion(id, QUESTIONS[0]?.id ?? "", { option: 0 });
  await server.answerQuestion(id, QUESTIONS[1]?.id ?? "", { option: 0 });
  server.endSignIn();
  return id;
}

const openRow = (): void => {
  fireEvent.click(screen.getAllByRole("link", { name: OPEN })[0] ?? document.body);
};

async function openSession(): Promise<void> {
  await told(FOX);
  await screen.findAllByRole("link", { name: OPEN });
  openRow();
  await heading(TITLE);
}

async function openFromBook(): Promise<void> {
  follow("See the books");
  await heading("Books of Bookworm");
  fireEvent.click(await screen.findByRole("link", { name: `See the reading sessions in ${FOX}` }));
  await heading(FOX);
  fireEvent.click(await screen.findByRole("link", { name: /^See the reading session of / }));
  await heading(TITLE);
}

const paths = ({ history }: Device): readonly string[] =>
  history
    .entries()
    .slice(0, history.current() + 1)
    .map(({ path }) => path);

test("SCREEN-105 a row of the days opens the reading session, and Back returns to the reader", async () => {
  const app = await openReader(readOne);
  await openSession();

  expect(app.history.entry().path).toBe("/household/reader/session");
  await told("Friday, March 13");
  expect(main().textContent).toContain("Aesop");

  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  await app.history.moved();
  await heading("Bookworm");
});

test("SCREEN-105 a row of a book opens it, and Back returns to the book, also after a reload", async () => {
  const app = await openReader(readOne);
  await openFromBook();
  expect(app.history.entry().path).toBe("/household/reader/book/session");
  await told("Friday, March 13");

  app.close();
  const again = await app.open();
  await heading(TITLE);
  await told("Friday, March 13");

  again.logic.navigation.back();
  await app.history.moved();
  await heading(FOX);
  again.logic.navigation.back();
  await app.history.moved();
  await heading("Books of Bookworm");
});

test("SCREEN-105 a link is named by the book and the start, and one not handed in opens nothing", async () => {
  await openReader(async (server) => {
    await readOne(server);
    await readOne(server, { day: "2026-03-12", unfinished: true });
  });
  await told("Not finished yet.");

  const links = screen.getAllByRole("link", { name: OPEN });
  expect(links).toHaveLength(1);
  expect(links[0]?.getAttribute("aria-label")).toMatch(/^See the reading session in The Fox and the Crow, \d/);
  expect(links[0]?.textContent).toBe(FOX);
  const rows = within(main()).getAllByRole("listitem");
  expect(rows[0]?.textContent).toContain("20 min");
  expect(within(rows[1] ?? main()).queryByRole("link")).toBeNull();
  expect(within(rows[1] ?? main()).queryByRole("button")).toBeNull();
});

test("SCREEN-105 earlier days that a press showed still show after Back", async () => {
  const app = await openReader(async (server) => {
    await readOne(server);
    await readOne(server, { day: "2026-01-02" });
  });
  fireEvent.click(await screen.findByRole("button", { name: "Show earlier days" }));
  await told("Friday, January 2");
  openRow();
  await heading(TITLE);

  app.logic.navigation.back();
  await app.history.moved();
  await heading("Bookworm");

  await told("Friday, January 2");
});

/** The household screen shows, one move from where the app was, with nothing of the screens between. */
async function showsHousehold(app: Opened): Promise<void> {
  await heading("The household");
  await app.history.moved();
  expect(app.history.entry().path).toBe("/household");
  expect(paths(app)).toEqual(["/", "/household"]);
}

function countMoves({ history }: Device): () => number {
  let moves = 0;
  history.onMove(() => {
    moves += 1;
  });
  return () => moves;
}

test("SCREEN-105 without a chosen reading session the household screen shows, in one move", async () => {
  const app = await openReader(readOne);
  const moves = countMoves(app);

  app.logic.navigation.open("readerSession");

  await showsHousehold(app);
  expect(moves()).toBe(1);
});

test("SCREEN-105 with a reading session of another reader the household screen shows", async () => {
  const app = await openReader(async (server) => {
    await readOne(server);
    server.holdSignIn(sibling);
  });
  await openSession();
  await told("Friday, March 13");
  app.logic.navigation.back();
  await app.history.moved();
  app.logic.navigation.back();
  await app.history.moved();
  app.logic.household.choose(sibling.id);
  await heading("Alice");
  const moves = countMoves(app);

  app.logic.navigation.open("readerSession");

  await showsHousehold(app);
  expect(moves()).toBe(1);
});

test.each([
  ["no reader", null, "/household/reader/session"],
  ["no reader", null, "/household/reader/book/session"],
  ["an unknown reader", unknownId, "/household/reader/session"],
  ["an unknown reader", unknownId, "/household/reader/book/session"],
])("SCREEN-105 with %s chosen the household screen shows (%#)", async (_, readerId, path) => {
  const made = device([], storyteller);
  made.server.holdSignIn(storyteller);
  made.history.visit(path);
  if (readerId !== null) {
    made.storage.setItem(`dogear.chosenReader.${storyteller.id}`, JSON.stringify({ readerId }));
  }

  const app = { ...made, ...(await made.open()) };

  await showsHousehold(app);
});

/** The core server answers one reading session as unknown until it is told otherwise. */
function losable(server: FakeCoreServer): { lose: (isLost: boolean) => void; asked: () => number } {
  const request = server.getReadingSessionOfReader;
  let lost = false;
  let asked = 0;
  server.getReadingSessionOfReader = async (readerId, id) => {
    asked += 1;
    return lost ? { kind: "rejected", code: "reading_session_unknown" } : request(readerId, id);
  };
  return {
    lose: (isLost) => {
      lost = isLost;
    },
    asked: () => asked,
  };
}

test("SCREEN-105 an unknown reading session shows the household, and is asked for again when chosen again", async () => {
  let core: ReturnType<typeof losable> | undefined;
  const app = await openReader(async (server) => {
    core = losable(server);
    await readOne(server);
  });
  const tapAgain = async (): Promise<void> => {
    follow("Bookworm Reader");
    await heading("Bookworm");
    await screen.findAllByRole("link", { name: OPEN });
    openRow();
  };
  core?.lose(true);
  await told(FOX);
  await screen.findAllByRole("link", { name: OPEN });
  openRow();
  await showsHousehold(app);
  expect(document.body.textContent).not.toContain(AWAY);

  await tapAgain();
  await showsHousehold(app);
  expect(core?.asked()).toBe(2);
  expect(document.body.textContent).not.toContain(AWAY);

  core?.lose(false);
  await tapAgain();
  await heading(TITLE);
  await told("Friday, March 13");
  expect(core?.asked()).toBe(3);
});

test("SCREEN-105 one that becomes unknown while its screen shows leads to the household", async () => {
  let core: ReturnType<typeof losable> | undefined;
  const app = await openReader(async (server) => {
    core = losable(server);
    await readOne(server);
  });
  await openSession();
  await told("Friday, March 13");
  core?.lose(true);

  await app.logic.wake();

  await showsHousehold(app);
});

test("SCREEN-105 a late answer about an earlier choice moves nobody", async () => {
  const app = await openReader(async (server) => {
    await readOne(server);
  });
  await told(FOX);
  app.server.pause();
  app.logic.readerSession.choose(unknownId, "readerSession");
  await heading(TITLE);
  app.logic.navigation.back();
  await app.history.moved();
  await heading("Bookworm");
  await screen.findAllByRole("link", { name: OPEN });
  openRow();
  await heading(TITLE);

  app.server.resume();

  await told("Friday, March 13");
  await heading(TITLE);
  expect(app.history.entry().path).toBe("/household/reader/session");
});

/** Close the page and open the app at this path, as a person does who types it. */
async function openAt(app: Opened, path: string): Promise<Opened> {
  app.close();
  app.history.visit(path);
  return { ...app, ...(await app.open()) };
}

test.each([
  ["no book", null],
  ["a book of another reader", { readerId: sibling.id, bookId: unknownId }],
])("SCREEN-105 below a book, with %s chosen the household shows, and else the reading session", async (_, chosen) => {
  const app = await openReader(async (server) => {
    await readOne(server);
    server.holdSignIn(sibling);
  });
  await openSession();
  await told("Friday, March 13");
  if (chosen !== null) {
    app.storage.setItem(`dogear.chosenReaderBook.${storyteller.id}`, JSON.stringify(chosen));
  }

  const below = await openAt(app, "/household/reader/session");
  await heading(TITLE);
  await told("Friday, March 13");

  const ofBook = await openAt(below, "/household/reader/book/session");

  await showsHousehold(ofBook);
});

test("SCREEN-105 below a book that the books of the reader lack by now, the household shows", async () => {
  let gone = false;
  const app = await openReader(async (server) => {
    const list = server.listBooksOfReader;
    server.listBooksOfReader = async (readerId) => (gone ? { kind: "confirmed", data: [] } : list(readerId));
    await readOne(server);
  });
  await openFromBook();
  app.logic.navigation.back();
  await app.history.moved();
  app.logic.navigation.back();
  await app.history.moved();
  await heading("Books of Bookworm");
  gone = true;
  await app.logic.wake();
  await told("Bookworm has no books yet.");

  // Forward in the history of the browser, past the screen of the book.
  app.history.go(2);
  await app.history.moved();

  await showsHousehold(app);
});

test("SCREEN-105 a reader who opens its path sees the books, and signed out the path stays", async () => {
  const made = device();
  made.server.holdSignIn(child);
  made.history.visit("/household/reader/session");
  await made.open();
  await heading("Books");
  await made.history.moved();
  expect(made.history.entry().path).toBe("/");

  const out = device();
  out.history.visit("/household/reader/book/session");
  await out.open();
  await heading("Sign in");
  expect(out.history.entry().path).toBe("/household/reader/book/session");
});

test("SCREEN-105 it shows the reading time, the score, the summary, the findings, the questions and the words", async () => {
  await openReader(async (server) => readWithQuestions(server));
  await openSession();
  await told("The crow dropped the cheese.");

  const text = main().textContent;
  expect(text).toContain("20 min");
  expect(text).toContain("This earned");
  expect(within(main()).getAllByRole("heading", { level: 2 }).map((each) => each.textContent)).toEqual([
    "The summary",
    "Questions",
    "Unknown words",
  ]);
  expect(text).toContain("Any remarks about the summary show once every question has its answer.");
  expect(text).toContain("Question 1 of");
  expect(text).toContain("The answer is right.");
  expect(text).toContain("The answer is not right.");
  expect(text).toContain("Not answered yet.");
  expect(text).toContain("A question between the lines");
  expect(text).toContain("This shows it, on page 2:");
  expect(text).toContain("perched");
  expect(text).toContain("The app did not find this word on the pages.");
  expect(text).not.toContain("learned");
  const [right, wrong] = Array.from(main().querySelectorAll(".asked"), (each) =>
    Array.from(each.querySelectorAll("li"), (option) => option.textContent),
  );
  expect(right?.[0]).toBe("The crowright answeranswer given");
  expect(wrong).toEqual(["To flyanswer given", "To singright answer", "To sleep"]);
  const looks = Array.from(main().querySelectorAll(".asked li"), (each) => each.className);
  expect(new Set(looks)).toEqual(new Set([""]));
});

test("SCREEN-105 the screen holds no control apart from Back, and sends nothing that writes", async () => {
  const app = await openReader(async (server) => readWithQuestions(server));
  const written = app.server.received.length;
  await openSession();
  await told("The crow dropped the cheese.");

  expect(within(main()).getAllByRole("button").map((each) => each.textContent)).toEqual(["Back"]);
  expect(within(main()).queryByRole("link")).toBeNull();
  expect(main().querySelector("input, textarea, select")).toBeNull();
  expect(app.server.received).toHaveLength(written);
  expect(app.server.scans.length).toBeLessThanOrEqual(1);
});

test("SCREEN-105 the findings of both kinds show once every question has its answer", async () => {
  await openReader(async (server) => {
    const id = await readWithQuestions(server);
    server.holdSignIn(child);
    const answer = await server.getReadingSession(id);
    const data = answer.kind === "confirmed" ? answer.data : null;
    for (const question of [
      ...(data?.questions ?? []),
      ...(data?.inferentialQuestions ?? []),
      ...(data?.wordQuestions ?? []),
    ]) {
      await server.answerQuestion(id, question.id, { option: question.chosenOption ?? question.rightOption });
    }
    server.endSignIn();
  });
  await openSession();

  await told("The summary leaves this out:");
  expect(within(main()).getByRole("heading", { level: 2, name: "About the summary" })).toBeDefined();
  expect(main().textContent).toContain("This went differently:");
  expect(main().textContent).not.toContain("Any remarks about the summary");
});

test("SCREEN-105 without a summary, a question or a named word, one line each", async () => {
  await openReader(async (server) => readOne(server, { scanned: false, goals: ["vocabulary"], words: [] }));
  await openSession();

  await told("Handed in without a summary.");
  expect(main().textContent).toContain("No unknown words were named.");
  expect(main().textContent).not.toContain("Any remarks");
});

test("SCREEN-105 a reader who was not asked for words has no part about them", async () => {
  await openReader(readOne);
  await openSession();

  await told("The questions are not made yet.");
  expect(main().textContent).not.toContain("Unknown words");
});

test("SCREEN-105 while the questions are awaited no word is said to lack an explanation, and wake shows them", async () => {
  let id = "";
  const app = await openReader(async (server) => {
    id = await readOne(server, { goals: ["vocabulary"], words: ["perched"] });
  });
  await openSession();
  await told("perched");
  expect(main().textContent).toContain("The questions are not made yet.");
  expect(main().textContent).not.toContain("This word has no explanation.");
  expect(main().textContent).not.toContain("Questions are being made");

  app.server.holdSignIn(child);
  await app.server.requestAssessment(id, { language: "en" });
  await app.server.getReadingSession(id);
  app.server.holdSignIn(storyteller);
  await app.logic.wake();

  await told("Here “perched” means");
  expect(main().textContent).not.toContain("The questions are not made yet.");
});

test("SCREEN-105 awaited and out of reach are told once, and it is asked again", async () => {
  const app = await openReader(readOne);
  await told(FOX);
  await screen.findAllByRole("link", { name: OPEN });
  app.server.pause();
  openRow();
  await told("The reading is on its way…");
  app.server.resume();
  await told("Friday, March 13");

  app.logic.navigation.back();
  await app.history.moved();
  await screen.findAllByRole("link", { name: OPEN });
  app.server.goDown();
  app.logic.readerSession.choose(unknownId, "readerSession");
  await heading(TITLE);
  await told(AWAY);
  expect(main().textContent.split(AWAY)).toHaveLength(2);
  expect(app.scheduler.delays().length).toBeGreaterThan(0);

  app.server.comeUp();
  await app.logic.wake();
  await settled();
  // The core server knows no such reading session.
  await heading("The household");
});

test("SCREEN-105 after the visit the device holds identifiers and nothing else of the reading session", async () => {
  const app = await openReader(async (server) => readWithQuestions(server));
  await openSession();
  await told("The crow dropped the cheese.");

  const stored = app.storage.getItem(`dogear.chosenReaderSession.${storyteller.id}`) ?? "";
  expect(Object.keys(JSON.parse(stored) as object)).toEqual(["readerId", "readingSessionId"]);
  for (const own of ["The crow dropped the cheese.", "perched"]) {
    expect(app.storage.getItem(`dogear.chosenReaderSession.${storyteller.id}`)).not.toContain(own);
  }
});

const TO_YOU = { en: /\b(you|your|yours)\b/i, nl: /\b(je|jij|jou|jouw|jullie)\b/i };
const JUDGES = {
  en: /\b(easy|difficult|hard|good|bad|better|worse|slow|behind)\b/i,
  nl: /\b(makkelijk|moeilijk|goed|slecht|beter|slechter|langzaam|achter)\b/i,
};

test.each(["en", "nl"] as const)("SCREEN-105 no text speaks to the parent as the reader or judges (%s)", async (language) => {
  // The explanation of "lantern" in the test data says "you".
  const app = await openReader(async (server) => readWithQuestions(server, ["perched"]));
  await openSession();
  await told("The crow dropped the cheese.");

  locale.value = language;
  await told(messages.value.readerSummaryTitle);
  const named = Array.from(main().querySelectorAll("[aria-label]"), (each) => each.getAttribute("aria-label"));
  // The right answer tag of the app says "goed antwoord" in Dutch: a mark of an option, not a verdict.
  const all = `${main().textContent} ${named.join(" ")}`.replaceAll(messages.value.rightAnswerTag, "");

  expect(all).not.toMatch(TO_YOU[language]);
  expect(all).not.toMatch(JUDGES[language]);
  app.close();
});
