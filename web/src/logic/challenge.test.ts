import { describe, expect, test, vi } from "vitest";

import { knownLanguage } from "../mock/language";
import {
  fakeBookId,
  fakeClock,
  fakeCoreServer,
  fakeCoverPixels,
  fakeCovers,
  fakeCoverStore,
  fakeHistory,
  fakePhotoScaler,
  fakePhotoStore,
  fakeScheduler,
  fakeStorage,
  fakeUuidSource,
  PASSWORD,
  settled,
} from "../test/fakes";
import { takeFaults } from "./faults";
import type { Challenge, WordQuestion } from "./ports";
import { createLogic, type Account, type Book } from ".";

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "storyteller" };
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };
const hare: Book = { ...fox, id: fakeBookId(2), title: "The Tortoise and the Hare" };
const minutes = 60_000;
const day = 24 * 60 * minutes;
const key = `dogear.challenge.${bookworm.id}`;

// The clock of the tests starts on 14 March.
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
    options: ["Right", "Wrong", "Also wrong"],
    rightOption: 0,
    quote: `The crow knew the word “${word}” well.`,
    askedAgain: true,
    word,
    explanation: `What “${word}” means.`,
    bookId: fox.id,
  };
}

const questions = ["beak", "perched", "flattery", "morsel", "glossy"].map((word, place) => question(place + 1, word));
const words: Challenge = {
  id: "00000000-0000-4000-8000-0000000000c3",
  kind: "earlier_words",
  state: "accepted",
  points: 15,
  target: 4,
  lastDay: "2026-03-20",
  questions,
};

function device(challenge: Challenge | null, books: readonly Book[] = [hare, fox]) {
  const server = fakeCoreServer([bookworm, storyteller], books);
  server.holdSignIn(bookworm);
  server.completeSummaries();
  if (challenge !== null) {
    server.offerChallenge(bookworm, challenge);
  }
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  return {
    server,
    storage,
    clock,
    open: async () => {
      const scheduler = fakeScheduler();
      const history = fakeHistory("/");
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        coverPixels: fakeCoverPixels(),
        photos: fakePhotoScaler(),
        photoStore,
        coverStore: fakeCoverStore(),
        storage,
        history,
        clock,
        scheduler,
        newId,
        bookLanguage: knownLanguage("en"),
        reload: () => undefined,
      });
      history.onMove(logic.navigation.follow);
      await logic.wake();
      await settled();
      return { logic, scheduler, history };
    },
  };
}

type Device = ReturnType<typeof device>;
type Opened = Awaited<ReturnType<Device["open"]>>;

async function toChallenge({ logic }: Opened): Promise<void> {
  logic.navigation.open("challenge");
  await settled();
}

async function toBooks({ logic, history }: Opened): Promise<void> {
  logic.navigation.home();
  await history.moved();
  await settled();
}

async function toBook({ logic }: Opened, book: Book): Promise<void> {
  logic.books.choose(book.id);
  logic.unfinished.open();
  await settled();
}

const booksLine = (app: Opened) => app.logic.challenge.booksLine.value?.message ?? null;
const shown = (app: Opened) => app.logic.challenge.view.value;

function asQuestion(app: Opened) {
  const view = shown(app);
  if (view.kind !== "question") {
    throw new Error(`no question but ${view.kind}`);
  }
  return view.question;
}

async function choose(app: Opened, option: number): Promise<void> {
  app.logic.challenge.answerQuestion(option);
  await settled();
}

describe("SCREEN-078 the line of the books screen", () => {
  test.each([
    ["offered", speed, "challengeLineOffered"],
    ["running", { ...speed, state: "accepted" }, "challengeLineRunning"],
    ["met", { ...speed, state: "met" }, "challengeLineMet"],
  ])("a challenge that is %s has its line", async (_, challenge, message) => {
    const app = await device(challenge).open();

    expect(booksLine(app)).toBe(message);
  });

  test("without a challenge there is none", async () => {
    const app = await device(null).open();

    expect(booksLine(app)).toBeNull();
    await toChallenge(app);
    expect(shown(app).kind).toBe("none");
  });

  test.each([
    ["a kind", { ...speed, kind: "a_new_kind" }],
    ["a state", { ...speed, state: "paused" }],
  ])("%s that the app does not know shows nothing", async (_, challenge) => {
    const app = await device(challenge).open();

    expect(booksLine(app)).toBeNull();
    await toChallenge(app);
    expect(shown(app).kind).toBe("none");
  });

  test("a property that the app does not know changes nothing", async () => {
    const made = device(null);
    const answer = { challenge: { ...week, rarity: "rare" } };
    vi.spyOn(made.server, "askChallenge").mockResolvedValue({ kind: "confirmed", data: answer });
    const app = await made.open();

    expect(booksLine(app)).toBe("challengeLineOffered");
  });

  test.each(["postponed", "skipped"] as const)("after the offer is %s there is none", async (choice) => {
    const app = await device(week).open();
    await toChallenge(app);

    app.logic.challenge.answer(choice);
    await settled();
    await app.history.moved();
    await settled();

    expect(app.logic.view.screen.value).toBe("books");
    expect(booksLine(app)).toBeNull();
  });

  test("a check with an open question keeps its line, a finished one that is not met has none", async () => {
    const app = await device(words).open();
    await toChallenge(app);
    for (const option of [1, 1, 0, 0]) {
      await choose(app, option);
      app.logic.challenge.next();
    }
    expect(booksLine(app)).toBe("challengeLineRunning");

    await choose(app, 0);

    expect(booksLine(app)).toBeNull();
    app.logic.challenge.next();
    expect(shown(app)).toEqual({
      kind: "checked",
      result: { message: "challengeCheckSome", values: { right: "3", total: "5" } },
    });
  });
});

describe("DEVICE-020 the challenge is kept on the device", () => {
  async function kept(challenge: Challenge) {
    const made = device(challenge);
    await made.open();
    made.server.goDown();
    return made;
  }

  test.each([
    ["offer", speed, "offered"],
    ["run", { ...speed, state: "accepted" }, "running"],
  ])("a reload without a connection shows the %s, up to its last day", async (_, challenge, view) => {
    const made = await kept(challenge);
    made.clock.advance(6 * day);
    const onLastDay = await made.open();
    await toChallenge(onLastDay);
    expect(shown(onLastDay).kind).toBe(view);

    made.clock.advance(day);
    const after = await made.open();
    await toChallenge(after);

    expect(shown(after).kind).toBe("none");
    expect(booksLine(after)).toBeNull();
  });

  test("a met challenge still shows the day after its last day", async () => {
    const made = await kept({ ...week, state: "met", progress: 130 });
    made.clock.advance(7 * day);

    const app = await made.open();

    expect(booksLine(app)).toBe("challengeLineMet");
    await toChallenge(app);
    expect(shown(app).kind).toBe("met");
  });

  test("the answer of the core server replaces the kept one, and none removes it", async () => {
    const made = device(week);
    const app = await made.open();
    const asked = vi.spyOn(made.server, "askChallenge");

    asked.mockResolvedValue({ kind: "confirmed", data: {} });
    await app.logic.challenge.wake();
    await settled();

    expect(booksLine(app)).toBeNull();
    expect(made.storage.getItem(key)).toBe("{}");
  });

  test("a sign-out removes it, and another account sees nothing", async () => {
    const made = device(week);
    const app = await made.open();

    await app.logic.signOut.signOut();
    await settled();

    expect(made.storage.getItem(key)).toBeNull();
    app.logic.signInForm.changeName(storyteller.name);
    app.logic.signInForm.changePassword(PASSWORD);
    await app.logic.signInForm.submit();
    await settled();
    expect(booksLine(app)).toBeNull();
  });

  test("a met challenge that was opened stays away after a reload", async () => {
    const made = device({ ...week, state: "met", progress: 130 });
    const app = await made.open();
    expect(booksLine(app)).toBe("challengeLineMet");
    await toChallenge(app);
    await toBooks(app);
    expect(booksLine(app)).toBeNull();

    const again = await made.open();

    expect(booksLine(again)).toBeNull();
    await toChallenge(again);
    expect(shown(again).kind).toBe("met");
  });

  test("FAULT-001 a storage that refuses records a fault, and the challenge still shows", async () => {
    const made = device({ ...week, state: "met", progress: 130 });
    made.storage.refuseWrites();
    takeFaults();

    const app = await made.open();
    await toChallenge(app);
    await toBooks(app);

    expect(booksLine(app)).toBeNull();
    expect(takeFaults()).toContainEqual(expect.objectContaining({ kind: "storageRefused" }));
  });

  test.each([
    ["no object", 3],
    ["a challenge without a number", { challenge: { ...week, target: "many" } }],
    ["a question without options", { challenge: { ...words, questions: [{ id: "q" }] } }],
  ])("FAULT-001 a kept challenge that is %s records a fault and shows nothing", async (_, value) => {
    const made = device(null);
    await made.open();
    made.storage.setItem(key, JSON.stringify(value));
    made.server.goDown();
    takeFaults();

    const app = await made.open();

    expect(booksLine(app)).toBeNull();
    expect(takeFaults()).toContainEqual({ kind: "unreadableStoredValue", value: "challenge" });
  });

  test("it is asked for with the date of the device, on the screens that show it", async () => {
    const made = device(week);
    const asked = vi.spyOn(made.server, "askChallenge");
    const app = await made.open();
    expect(asked).toHaveBeenLastCalledWith("2026-03-14");

    app.logic.navigation.open("account");
    await settled();
    const before = asked.mock.calls.length;
    made.clock.advance(day);
    await app.logic.wake();
    expect(asked).toHaveBeenCalledTimes(before);

    await toBooks(app);

    expect(asked).toHaveBeenLastCalledWith("2026-03-15");
  });
});

describe("DEVICE-021 a challenge is answered with a connection", () => {
  test("an acceptance without a connection says so, keeps the offer, and a second tap sends again", async () => {
    const made = device(week);
    const app = await made.open();
    await toChallenge(app);
    const sent = vi.spyOn(made.server, "answerChallenge");
    made.server.goDown();

    app.logic.challenge.answer("accepted");
    await settled();

    expect(app.logic.challenge.notSaved.value).toBe(true);
    expect(shown(app).kind).toBe("offered");
    expect(app.logic.view.screen.value).toBe("challenge");

    made.server.comeUp();
    app.logic.challenge.answer("accepted");
    await settled();

    expect(sent).toHaveBeenCalledTimes(2);
    expect(sent).toHaveBeenLastCalledWith(week.id, { choice: "accepted", answeredAt: "2026-03-14T16:00:00.000Z" });
    expect(app.logic.challenge.notSaved.value).toBe(false);
    expect(shown(app).kind).toBe("running");
  });

  test("while an answer is under way another tap does nothing", async () => {
    const made = device(week);
    const app = await made.open();
    await toChallenge(app);
    const sent = vi.spyOn(made.server, "answerChallenge");
    made.server.pause();

    app.logic.challenge.answer("accepted");
    app.logic.challenge.answer("skipped");

    expect(app.logic.challenge.sending.value).toBe(true);
    expect(sent).toHaveBeenCalledTimes(1);
    made.server.resume();
    await settled();
    expect(app.logic.challenge.sending.value).toBe(false);
  });

  test("without a connection an answer to a question marks nothing and explains nothing", async () => {
    const made = device(words);
    const app = await made.open();
    await toChallenge(app);
    made.server.goDown();

    await choose(app, 1);

    expect(app.logic.challenge.notSaved.value).toBe(true);
    expect(asQuestion(app).number).toBe("1");
    expect(asQuestion(app).result).toBeNull();
    expect(asQuestion(app).aboutWord?.meaning).toBeNull();
    expect(asQuestion(app).options.map((option) => option.mark)).toEqual(["none", "none", "none"]);

    const reloaded = await made.open();
    await toChallenge(reloaded);
    expect(asQuestion(reloaded).result).toBeNull();

    made.server.comeUp();
    await choose(app, 1);

    expect(app.logic.challenge.notSaved.value).toBe(false);
    expect(asQuestion(app).options.map((option) => option.mark)).toEqual(["right", "chosen", "none"]);
    expect(asQuestion(app).aboutWord?.meaning?.word).toBe("beak");
  });

  test.each(["challenge_answered", "challenge_replaced"] as const)(
    "after %s the challenge of the core server shows, without a notice",
    async (code) => {
      const made = device(week);
      const app = await made.open();
      await toChallenge(app);
      const newer = { ...speed, id: "00000000-0000-4000-8000-0000000000c9" };
      made.server.offerChallenge(bookworm, newer);
      vi.spyOn(made.server, "answerChallenge").mockResolvedValue({ kind: "rejected", code });

      app.logic.challenge.answer("accepted");
      await settled();

      expect(app.logic.challenge.notSaved.value).toBe(false);
      expect(shown(app)).toMatchObject({ kind: "offered", task: { message: "challengeSpeed" } });
    },
  );

  test("a question that was answered elsewhere shows the recorded answer", async () => {
    const made = device(words);
    const app = await made.open();
    await toChallenge(app);
    await made.server.answerChallengeQuestion(words.id, questions[0]?.id ?? "", { option: 2 });

    await choose(app, 0);

    expect(app.logic.challenge.notSaved.value).toBe(false);
    expect(asQuestion(app).options.map((option) => option.mark)).toEqual(["right", "none", "chosen"]);
  });
});

describe("SCREEN-077 an offered challenge", () => {
  test("it says what it asks, the usual number, what it earns and its last day", async () => {
    const app = await device(speed).open();
    await toChallenge(app);

    expect(shown(app)).toEqual({
      kind: "offered",
      task: { message: "challengeSpeed", values: { title: fox.title, target: "115" } },
      rule: "challengeSpeedCounts",
      usual: {
        heading: "challengeUsualSpeed",
        statistics: [{ key: "reading_speed", value: "100", name: "statisticReadingSpeed" }],
      },
      earns: { message: "challengeEarns", values: { count: "30" } },
      until: { message: "challengeSayUntil", values: { day: "March 20" } },
      canPostpone: true,
    });
  });

  test("on its last day it cannot be postponed, and says that today is the last day", async () => {
    const made = device(week);
    made.clock.advance(6 * day);
    const app = await made.open();
    await toChallenge(app);

    expect(shown(app)).toMatchObject({
      kind: "offered",
      canPostpone: false,
      until: { message: "challengeSayToday" },
    });
  });

  test("a check of words asks a number of right answers and tells no usual number", async () => {
    const app = await device({ ...words, state: "offered" }).open();
    await toChallenge(app);

    expect(shown(app)).toMatchObject({
      kind: "offered",
      task: { message: "challengeWords", values: { target: "4" } },
      rule: null,
      usual: null,
    });
  });
});

describe("SCREEN-079 and SCREEN-081 a speed is told before reading", () => {
  const running = { ...speed, state: "accepted" };

  test("the book screen of its book names it, and no other", async () => {
    const app = await device(running).open();
    await toBook(app, fox);
    expect(app.logic.challenge.bookLine.value).toEqual({
      message: "challengeBookLine",
      values: { target: "115" },
    });

    await toBooks(app);
    await toBook(app, hare);

    expect(app.logic.challenge.bookLine.value).toBeNull();
  });

  test.each([
    ["offered", speed],
    ["met", { ...speed, state: "met" }],
  ])("a speed that is %s names nothing at the book", async (_, challenge) => {
    const app = await device(challenge).open();
    await toBook(app, fox);

    expect(app.logic.challenge.bookLine.value).toBeNull();
  });

  test("the run says how it counts", async () => {
    const app = await device(running).open();
    await toChallenge(app);

    expect(shown(app)).toMatchObject({ kind: "running", rule: "challengeSpeedCounts", bookId: fox.id });
  });

  test.each([
    ["a speed", { ...speed, state: "accepted", progress: 108 }, "challengeSpeedOnScreen", "108", "115"],
    ["a week", { ...week, state: "accepted", progress: 60 }, "challengeWeekOnScreen", "60", "125"],
  ])(
    "the run of %s says how far it is, without the words of its title",
    async (_, challenge, message, progress, target) => {
      const app = await device(challenge).open();
      await toChallenge(app);

      expect(shown(app)).toMatchObject({ kind: "running", progress: { message, values: { progress, target } } });
    },
  );

  test.each([
    ["whose book left the list", speed, [hare]],
    ["without a book", { ...speed, bookId: undefined }, [hare, fox]],
  ])("a speed challenge %s shows nothing on any screen", async (_, challenge, books) => {
    const { bookId, ...rest } = { ...challenge, state: "accepted" };
    const app = await device(bookId === undefined ? rest : { ...rest, bookId }, books).open();

    expect(booksLine(app)).toBeNull();
    expect(app.logic.challenge.submittedLine.value).toBeNull();
    await toChallenge(app);
    expect(shown(app).kind).toBe("none");
  });
});

describe("SCREEN-080 a challenge after reading", () => {
  const line = (app: Opened) => app.logic.challenge.submittedLine.value;

  test.each([
    [
      "a speed with progress",
      { ...speed, state: "accepted", progress: 108 },
      { message: "challengeSpeedSoFar", values: { progress: "108", target: "115" } },
    ],
    [
      "a speed without",
      { ...speed, state: "accepted" },
      { message: "challengeSpeedRuns", values: { target: "115" } },
    ],
    [
      "a week with progress",
      { ...week, state: "accepted", progress: 60 },
      { message: "challengeWeekSoFar", values: { progress: "60", target: "125" } },
    ],
    ["a week without", { ...week, state: "accepted" }, { message: "challengeWeekRuns", values: { target: "125" } }],
    ["met", { ...week, state: "met" }, { message: "challengeLineMet", values: {} }],
    ["offered", week, null],
    ["a check that runs", words, null],
    ["a check that is met", { ...words, state: "met" }, null],
  ])("%s", async (_, challenge, expected) => {
    const app = await device(challenge).open();

    expect(line(app)).toEqual(expected);
  });

  test("nothing once the met one was opened", async () => {
    const app = await device({ ...week, state: "met" }).open();
    await toChallenge(app);

    expect(line(app)).toBeNull();
  });
});

describe("SCREEN-082 a check of words", () => {
  test("asks one question at a time and counts at the end", async () => {
    const app = await device(words).open();
    await toChallenge(app);
    for (const [place, option] of [0, 0, 1, 0, 0].entries()) {
      expect(asQuestion(app).number).toBe(String(place + 1));
      expect(asQuestion(app).count).toBe("5");
      await choose(app, option);
      expect(asQuestion(app).result).not.toBeNull();
      app.logic.challenge.next();
    }

    expect(shown(app)).toEqual({
      kind: "met",
      earned: { message: "challengeEarned", values: { count: "15" } },
      result: { message: "challengeCheckSome", values: { right: "4", total: "5" } },
    });
    await toBooks(app);
    expect(booksLine(app)).toBeNull();
  });

  test("all right has its own sentence", async () => {
    const all = questions.map((asked) => ({ ...asked, chosenOption: 0 }));
    const app = await device({ ...words, state: "met", questions: all }).open();
    await toChallenge(app);

    expect(shown(app)).toMatchObject({ result: { message: "challengeCheckAll", values: { total: "5" } } });
  });

  test("a met check still asks its open question, and counts as opened only after it", async () => {
    const four = questions.map((asked, place) => (place < 4 ? { ...asked, chosenOption: 0 } : asked));
    const app = await device({ ...words, state: "met", questions: four }).open();
    await toChallenge(app);
    expect(asQuestion(app).number).toBe("5");
    await toBooks(app);
    expect(booksLine(app)).toBe("challengeLineMet");
  });

  test("a reload after two answers goes on at the third", async () => {
    const made = device(words);
    const app = await made.open();
    await toChallenge(app);
    for (const option of [0, 0]) {
      await choose(app, option);
      app.logic.challenge.next();
    }

    const reloaded = await made.open();
    await toChallenge(reloaded);

    expect(asQuestion(reloaded).number).toBe("3");
  });

  test("a word whose book was deleted is asked without its word and explanation", async () => {
    const [first] = questions;
    const bare: WordQuestion = {
      id: first?.id ?? "",
      text: "What does “beak” mean here?",
      options: ["Right", "Wrong", "Also wrong"],
      rightOption: 0,
      quote: "The crow opened its beak.",
      askedAgain: true,
    };
    const app = await device({ ...words, questions: [bare] }).open();
    await toChallenge(app);

    expect(asQuestion(app).hint).toBe("wordAgainHintOther");
    await choose(app, 0);
    expect(asQuestion(app).aboutWord?.meaning).toBeNull();
  });
});

describe("DEVICE-017 the balance after a challenge", () => {
  test("the books screen asks for it again after the answers to a check", async () => {
    const made = device(words);
    const balance = vi.spyOn(made.server, "getBalance");
    const app = await made.open();
    await toChallenge(app);
    for (const option of [0, 0, 0, 0]) {
      await choose(app, option);
      app.logic.challenge.next();
    }
    const before = balance.mock.calls.length;

    await toBooks(app);

    expect(balance.mock.calls.length).toBeGreaterThan(before);
    expect(app.logic.balance.line.value?.values).toEqual({ count: "15" });
  });

  test("a challenge that another device met asks for it again", async () => {
    const made = device(week);
    const balance = vi.spyOn(made.server, "getBalance");
    const app = await made.open();
    const before = balance.mock.calls.length;
    made.server.offerChallenge(bookworm, { ...week, state: "met" });

    await app.logic.challenge.wake();
    await settled();

    expect(balance.mock.calls.length).toBeGreaterThan(before);
  });

  test("a hand-in asks for the challenge again, and a met one asks for the balance", async () => {
    const made = device({ ...week, state: "accepted" });
    const asked = vi.spyOn(made.server, "askChallenge");
    const app = await made.open();
    await toBook(app, fox);
    app.logic.bookmarks.start();
    made.clock.advance(20 * minutes);
    app.logic.reading.stop();
    await settled();
    app.logic.reading.markScanned(true);
    app.logic.reading.changeDraft("A fox outwits a crow.");
    const before = asked.mock.calls.length;
    asked.mockResolvedValue({ kind: "confirmed", data: { challenge: { ...week, state: "met", progress: 125 } } });

    app.logic.reading.submit();
    await settled();

    expect(app.logic.view.screen.value).toBe("submitted");
    expect(asked.mock.calls.length).toBeGreaterThan(before);
    expect(app.logic.challenge.submittedLine.value?.message).toBe("challengeLineMet");
  });
});
