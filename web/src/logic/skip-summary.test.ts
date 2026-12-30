// A summary that the tier explorer skipped, on the logic of the app: what the screens show of the way back, what
// ends it, and what reaches the core server.
import { describe, expect, test } from "vitest";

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
  fakeUuid,
  fakeUuidSource,
  pagePhoto,
  PASSWORD,
  settled,
  type FakeClock,
  type FakeCoreServer,
  type FakeHistory,
  type FakeScheduler,
  type FakeStorage,
} from "../test/fakes";
import { createLogic, type Account, type Book, type Logic } from ".";

const explorer: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [knownLanguage("en")],
  tier: "explorer",
  goals: ["comprehension"],
};
const storyteller: Account = { ...explorer, id: "00000000-0000-4000-8000-00000000000c", name: "storyteller", role: "parent" };
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };
const hare: Book = { ...fox, id: fakeBookId(2), title: "The Hare and the Tortoise" };
const asBookworm = { name: explorer.name, password: PASSWORD };
const text = "A fox outwits a crow.";
const minutes = 60_000;

interface OpenApp {
  readonly logic: Logic;
  readonly scheduler: FakeScheduler;
  readonly history: FakeHistory;
}

interface Device extends OpenApp {
  readonly server: FakeCoreServer;
  readonly storage: FakeStorage;
  readonly clock: FakeClock;
  /** A reload, or a second tab. */
  readonly open: () => OpenApp;
}

/** A device on which a reader of the tier explorer is signed in. */
async function device(account: Account = explorer): Promise<Device> {
  const server = fakeCoreServer([account, storyteller], [fox, hare]);
  const storage = fakeStorage();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  const photoStore = fakePhotoStore();
  const open = (): OpenApp => {
    const scheduler = fakeScheduler();
    const history = fakeHistory("/");
    const logic = createLogic({
      api: server,
      covers: fakeCovers,
      photos: fakePhotoScaler(),
      photoStore,
      coverStore: fakeCoverStore(),
      coverPixels: fakeCoverPixels(),
      storage,
      history,
      clock,
      scheduler,
      newId,
      bookLanguage: knownLanguage("en"),
      reload: () => undefined,
    });
    history.onMove(logic.navigation.follow);
    return { logic, scheduler, history };
  };
  const app = open();
  await app.logic.signIn.signIn(asBookworm);
  await settled();
  return { server, storage, clock, open, ...app };
}

const first = fakeUuid(1);

/** Read a page of the book for twenty minutes, up to the summary screen. */
async function read({ logic, clock }: Device, bookId = fox.id, words: readonly string[] = []): Promise<string> {
  logic.reading.start(bookId);
  clock.advance(20 * minutes);
  logic.reading.stop();
  logic.scanning.add(pagePhoto());
  await settled();
  logic.reading.markScanned(true);
  if (words.length > 0) {
    logic.reading.changeWords(() => ({ words: words.map((word) => ({ text: word, way: "typed" })), leftOut: [] }));
  }
  logic.reading.markWordsDone(true);
  const shown = logic.reading.session.value;
  return shown.kind === "none" ? "" : shown.id;
}

/** Send all, and ask for the questions until they are there. */
async function withQuestions(app: OpenApp): Promise<void> {
  await app.logic.reading.flush();
  await settled();
  app.scheduler.runNext();
  await settled();
}

async function skip(made: Device, typed = "A fox", words: readonly string[] = []): Promise<string> {
  const id = await read(made, fox.id, words);
  made.logic.reading.changeDraft(typed);
  made.logic.view.skipSummary();
  await withQuestions(made);
  return id;
}

function held(logic: Logic, id: string) {
  return logic.reading.sessions.value.find((session) => session.id === id);
}

function summariesReceived(server: FakeCoreServer): unknown[] {
  return server.received.filter((write) => write.kind === "summary").map((write) => write.content);
}

async function questionsOfServer(server: FakeCoreServer, id: string) {
  const answer = await server.getReadingSession(id);
  if (answer.kind !== "confirmed") {
    throw new Error("The reading session is not there.");
  }
  return answer.data;
}

describe("SCREEN-106 the skip", () => {
  test.each([
    ["explorer", ["comprehension"], true],
    ["navigator", ["comprehension"], false],
    ["starter", ["comprehension"], false],
    ["explorer", ["reading_speed"], false],
  ] as const)("SCREEN-106 a reader of the tier %s with the goals %j is offered a skip: %s", async (tier, goals, offered) => {
    const made = await device({ ...explorer, tier, goals });
    await read(made);

    expect(made.logic.view.summarySkippable.value).toBe(offered);
    expect(made.logic.view.writingSummary.value).toBe(false);
  });

  test("SCREEN-106 SCREEN-009 the skip goes on, sends no typed text, and keeps it", async () => {
    const made = await device();
    const id = await skip(made);

    expect(made.logic.view.screen.value).toBe("submitted");
    expect(summariesReceived(made.server)).toMatchObject([{ completedAt: expect.any(String) as unknown }]);
    expect(held(made.logic, id)).toMatchObject({ skipped: true, draft: "A fox" });
    expect(made.logic.view.readingSaved.value).toBe(true);
    expect(made.logic.view.canWriteSummary.value).toBe(true);
    expect(made.logic.view.summaryStillOpen.value).toBe("summaryStillOpen");
  });

  test("SCREEN-106 DEVICE-003 offline the skip goes on, and the hand-in is sent later", async () => {
    const made = await device();
    await read(made);
    made.server.goDown();

    made.logic.view.skipSummary();
    await settled();
    expect(made.logic.view.screen.value).toBe("submitted");
    made.server.comeUp();
    await made.logic.wake();
    await settled();

    expect(summariesReceived(made.server)).toHaveLength(1);
  });
});

describe("SCREEN-107 the way back", () => {
  test("SCREEN-107 Back shows the summary screen with the typed text, and Back and the skip lead back", async () => {
    const made = await device();
    const id = await skip(made);
    const writes = made.server.received.length;

    for (const leave of [made.logic.view.leaveSummary, made.logic.view.skipSummary]) {
      made.logic.view.writeSummary(id);
      expect(made.logic.view.screen.value).toBe("summary");
      expect(made.logic.view.writingSummary.value).toBe(true);
      expect(made.logic.view.draft.value).toBe("A fox");
      expect(made.logic.view.summaryMoment.value).not.toBeNull();
      expect(made.logic.view.summarySkippable.value).toBe(true);
      expect(made.logic.view.summaryOptional.value).toBe(false);
      leave();
      expect(made.logic.view.screen.value).toBe("submitted");
    }
    await settled();

    expect(made.server.received).toHaveLength(writes);
  });

  test("SCREEN-107 a summary that is handed in there reaches the core server, and Back is gone", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft(text);

    made.logic.reading.submit();
    await withQuestions(made);

    expect(made.logic.view.screen.value).toBe("submitted");
    expect(made.logic.view.summary.value).toBe(text);
    expect(made.logic.view.summarySaved.value).toBe(true);
    expect(made.logic.view.canWriteSummary.value).toBe(false);
    expect(made.logic.view.summaryStillOpen.value).toBeNull();
    expect(summariesReceived(made.server).at(-1)).toMatchObject({ text });
    expect((await questionsOfServer(made.server, id)).questions?.length).toBeGreaterThan(0);
  });

  test("SCREEN-107 the browser's Back on the reopened screen of a book leaves it, and no summary screen stays", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    made.logic.navigation.open("book");
    made.logic.view.writeSummary(id);
    expect(made.logic.view.screen.value).toBe("summary");

    made.history.go(-1);
    await made.history.moved();
    expect(made.logic.view.screen.value).toBe("books");
    made.logic.navigation.open("book");

    expect(made.logic.view.screen.value).toBe("book");
    expect(made.logic.view.writingSummary.value).toBe(false);
  });

  test("SCREEN-107 after Done the book screen offers it for this book and for no other", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    made.logic.books.choose(hare.id);
    expect(made.logic.view.skippedOfBook.value).toBeNull();
    made.logic.books.choose(fox.id);
    made.logic.navigation.open("book");
    await settled();

    expect(made.logic.view.skippedOfBook.value).toBe(id);
    expect(made.logic.view.bookSummaryHint.value).toBe("summaryStillOpen");
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft(text);
    made.logic.reading.submit();
    await withQuestions(made);

    expect(made.logic.view.screen.value).toBe("submitted");
    expect(summariesReceived(made.server).at(-1)).toMatchObject({ text });
    expect(made.logic.view.skippedOfBook.value).toBeNull();
  });

  test("SCREEN-107 a reading session in another book does not end it", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    await read(made, hare.id);
    made.logic.reading.changeDraft("A hare rests.");
    made.logic.reading.submit();
    await withQuestions(made);
    made.logic.view.showBooks();
    made.logic.books.choose(fox.id);
    made.logic.navigation.open("book");

    expect(made.logic.view.skippedOfBook.value).toBe(id);
    made.logic.view.writeSummary(id);
    expect(made.logic.view.draft.value).toBe("A fox");
    made.logic.reading.changeDraft(text);
    made.logic.reading.submit();
    await withQuestions(made);

    expect(summariesReceived(made.server).at(-1)).toMatchObject({ text });
  });

  test("SCREEN-107 a later reading session in the same book leaves the earlier one offered, without the hint", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    made.clock.advance(minutes);
    await read(made);
    made.logic.reading.changeDraft("The crow learns.");
    made.logic.reading.submit();
    await withQuestions(made);
    made.logic.view.showBooks();
    made.logic.navigation.open("book");
    await settled();

    expect(made.logic.view.skippedOfBook.value).toBe(id);
    // The questions beside the button are those of the later one: answering them ends nothing here.
    expect(made.logic.view.bookSummaryHint.value).toBeNull();
  });

  test("SCREEN-107 of two skipped ones the last is offered first, then the other", async () => {
    const made = await device();
    const earlier = await skip(made);
    made.logic.view.showBooks();
    made.clock.advance(minutes);
    const later = await skip(made);
    made.logic.view.showBooks();
    made.logic.navigation.open("book");

    expect(made.logic.view.skippedOfBook.value).toBe(later);
    made.logic.view.writeSummary(later);
    made.logic.reading.changeDraft(text);
    made.logic.reading.submit();
    await withQuestions(made);
    made.logic.view.showBooks();
    made.logic.navigation.open("book");

    expect(made.logic.view.skippedOfBook.value).toBe(earlier);
  });

  test("SCREEN-107 a finished book still offers it on its book screen", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    made.clock.advance(minutes);
    made.logic.reading.finishBook(fox.id);
    await made.logic.reading.flush();
    await settled();
    made.logic.books.choose(fox.id);
    made.logic.navigation.open("book");
    await settled();

    expect(made.logic.bookmarks.has.value).toBe(false);
    expect(made.logic.view.skippedOfBook.value).toBe(id);
  });

  test.each(["navigator", "starter"] as const)(
    "SCREEN-107 a parent changes the tier to %s meanwhile, and the summary is still handed in",
    async (tier) => {
      const made = await device();
      const id = await skip(made);
      made.server.holdSignIn(storyteller);
      await made.server.setTier(explorer.id, { givenTier: tier });
      made.server.holdSignIn(explorer);
      await made.logic.wake();

      expect(made.logic.view.canWriteSummary.value).toBe(true);
      made.logic.view.writeSummary(id);
      expect(made.logic.view.summaryField.value).toBe(true);
      expect(made.logic.view.canHandIn.value).toBe(true);
      made.logic.reading.changeDraft("  ");
      expect(made.logic.view.canHandIn.value).toBe(false);
      made.logic.reading.changeDraft(text);
      made.logic.reading.submit();
      await withQuestions(made);

      expect(summariesReceived(made.server).at(-1)).toMatchObject({ text });
    },
  );

  test("SCREEN-107 SCREEN-026 a summary that is too long cannot be handed in, and the room shows with the field only", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft("a".repeat(4001));

    expect(made.logic.view.canHandIn.value).toBe(false);
    expect(made.logic.view.summaryRoomNotice.value).toBe("rejectionSummaryTooLong");
    made.logic.view.leaveSummary();
    expect(made.logic.view.summaryRoomNotice.value).toBeNull();
  });

  test.each([
    ["starter", "comprehension"],
    ["navigator", "comprehension"],
    ["explorer", "reading_speed"],
  ] as const)(
    "SCREEN-107 a reading session of the tier %s with the goal %s that is handed in has no way back",
    async (tier, goal) => {
      const made = await device({ ...explorer, tier, goals: [goal] });
      await read(made);
      made.logic.reading.changeDraft(tier === "navigator" ? text : "");
      made.logic.reading.submit();
      await withQuestions(made);

      expect(made.logic.view.canWriteSummary.value).toBe(false);
      expect(made.logic.view.skippedOfBook.value).toBeNull();
    },
  );
});

describe("SCREEN-107 where the way back ends", () => {
  test.each(["questions", "inferentialQuestions", "wordQuestions"] as const)(
    "SCREEN-107 the first answer to one of the %s ends it and drops the typed text, also offline",
    async (kind) => {
      const made = await device({ ...explorer, goals: ["comprehension", "vocabulary"] });
      // A named word gives a word question beside the others.
      const id = await skip(made, "A fox", ["crow"]);
      const question = (await questionsOfServer(made.server, id))[kind]?.[0];
      made.server.goDown();
      expect(question).toBeDefined();

      made.logic.reading.answer(id, question?.id ?? "", 0);

      expect(made.logic.view.canWriteSummary.value).toBe(false);
      expect(made.logic.view.summaryStillOpen.value).toBeNull();
      expect(made.logic.view.skippedOfBook.value).toBeNull();
      expect(held(made.logic, id)).toMatchObject({ draft: "" });
    },
  );

  test("SCREEN-107 the answer on the book screen ends the offer there, and the device forgets it later", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();
    made.logic.navigation.open("questions");
    await settled();
    made.scheduler.runNext();
    await settled();
    expect(made.logic.quiz.question.value).not.toBeNull();

    made.logic.quiz.choose(0);
    await settled();
    expect(made.logic.view.skippedOfBook.value).toBeNull();
    made.logic.view.showBooks();
    await read(made, hare.id);
    made.logic.reading.changeDraft("A hare rests.");
    made.logic.reading.submit();
    await withQuestions(made);

    expect(held(made.logic, id)).toBeUndefined();
  });

  /** Another device answers the first question, and this one reads the reading session. */
  async function answeredElsewhere(made: Device, id: string): Promise<void> {
    const question = (await questionsOfServer(made.server, id)).questions?.[0];
    await made.server.answerQuestion(id, question?.id ?? "", { option: 0 });
    await made.logic.quiz.refresh();
    await settled();
  }

  test("SCREEN-107 an answer of another device ends it where there is no typed text", async () => {
    const made = await device();
    const id = await skip(made, "");

    await answeredElsewhere(made, id);

    expect(made.logic.view.canWriteSummary.value).toBe(false);
    expect(made.logic.view.summaryStillOpen.value).toBeNull();
  });

  test("SCREEN-107 DEVICE-007 with typed text it stays without the hint, and the refused text is kept", async () => {
    const made = await device();
    const id = await skip(made);

    await answeredElsewhere(made, id);

    expect(made.logic.view.canWriteSummary.value).toBe(true);
    // The hint would not be true: the question has its answer.
    expect(made.logic.view.summaryStillOpen.value).toBeNull();
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft(text);
    expect(made.logic.view.screen.value).toBe("summary");
    made.logic.reading.submit();
    await withQuestions(made);
    await withQuestions(made);

    expect(made.logic.reading.rejections.value).toMatchObject([{ code: "reading_session_not_awaiting_summary" }]);
    made.logic.view.showBooks();
    expect(made.logic.unsaved.sessions.value).toMatchObject([{ id, summary: text }]);
  });

  test("SCREEN-107 with typed text the book screen offers it without the hint", async () => {
    const made = await device();
    const id = await skip(made);
    await answeredElsewhere(made, id);
    made.logic.view.showBooks();
    made.logic.navigation.open("book");
    await settled();

    expect(made.logic.view.skippedOfBook.value).toBe(id);
    expect(made.logic.view.bookSummaryHint.value).toBeNull();
  });

  test("SCREEN-107 once the reader cleared that text and left the screen, the way back ends", async () => {
    const made = await device();
    const id = await skip(made);
    await answeredElsewhere(made, id);
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft("");
    // The screen stays while the reader writes.
    expect(made.logic.view.screen.value).toBe("summary");

    made.logic.view.leaveSummary();

    expect(made.logic.view.screen.value).toBe("submitted");
    expect(made.logic.view.canWriteSummary.value).toBe(false);
    expect(held(made.logic, id)).not.toHaveProperty("skipped");
  });

  test("SCREEN-107 a cleared text keeps the way back while no answer is known", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.writeSummary(id);
    made.logic.reading.changeDraft("");

    made.logic.view.leaveSummary();

    expect(made.logic.view.canWriteSummary.value).toBe(true);
  });

  test("SCREEN-107 the deletion of the book leaves no reading session on the device", async () => {
    const made = await device();
    const id = await skip(made);
    made.logic.view.showBooks();

    made.logic.deletion.ask(fox.id);
    await made.logic.deletion.confirm();
    await settled();

    expect(held(made.logic, id)).toBeUndefined();
  });
});

describe("SCREEN-107 the record and the connection", () => {
  test("SCREEN-107 DEVICE-001 a reload has Back and the typed text, and after Done the book offers it", async () => {
    const made = await device();
    const id = await skip(made);

    const reloaded = made.open();
    await reloaded.logic.wake();
    expect(reloaded.logic.view.screen.value).toBe("submitted");
    expect(reloaded.logic.view.canWriteSummary.value).toBe(true);
    reloaded.logic.view.writeSummary(id);
    expect(reloaded.logic.view.draft.value).toBe("A fox");
    reloaded.logic.view.leaveSummary();
    reloaded.logic.view.showBooks();

    const again = made.open();
    await again.logic.wake();
    again.logic.navigation.open("book");
    await settled();
    expect(again.logic.view.skippedOfBook.value).toBe(id);
  });

  test("SCREEN-107 DEVICE-001 an answer in one tab ends the way back in the other", async () => {
    const made = await device();
    const id = await skip(made);
    const other = made.open();
    await other.logic.wake();

    other.logic.reading.answer(id, "00000000-0000-4000-9000-000000000001", 0);
    made.logic.reading.reload();

    expect(made.logic.view.canWriteSummary.value).toBe(false);
  });

  test("SCREEN-107 DEVICE-019 offline, the skip and the summary reach the core server as one write with the words", async () => {
    const made = await device({ ...explorer, goals: ["comprehension", "vocabulary"] });
    made.logic.reading.start(fox.id);
    made.clock.advance(20 * minutes);
    made.logic.reading.stop();
    made.logic.reading.markScanned(true);
    made.logic.reading.changeWords(() => ({ words: [{ text: "crow", way: "typed" }], leftOut: [] }));
    made.logic.reading.markWordsDone(true);
    await made.logic.reading.flush();
    made.server.goDown();
    made.logic.view.skipSummary();
    made.logic.view.writeSummary(first);
    made.logic.reading.changeDraft(text);
    made.logic.reading.submit();
    await settled();
    made.server.comeUp();

    await made.logic.wake();
    await settled();

    expect(summariesReceived(made.server)).toMatchObject([{ text, unknownWords: [{ text: "crow", way: "typed" }] }]);
  });

  test("SCREEN-107 the answer to the empty hand-in is on its way: the core server ends with the summary", async () => {
    const made = await device();
    await read(made);
    await made.logic.reading.flush();
    made.server.pause();
    made.logic.view.skipSummary();
    made.logic.view.writeSummary(first);
    made.logic.reading.changeDraft(text);
    made.logic.reading.submit();

    made.server.resume();
    await made.logic.reading.flush();
    await settled();

    expect(made.logic.reading.rejections.value).toEqual([]);
    expect(await questionsOfServer(made.server, first)).toMatchObject({ summary: { text } });
  });
});
