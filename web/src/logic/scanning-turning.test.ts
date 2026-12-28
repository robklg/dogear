// Text that does not stand upright: the app turns the photo, or tells the reader.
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
  pagePhoto,
  settled,
} from "../test/fakes";
import {
  idAt,
  keptDevice,
  later,
  madeScanning,
  PHOTO,
  read,
  refused,
  SIDEWAYS,
  UPRIGHT,
  useLeftHalf,
  withPhoto,
  type ScanAnswer,
} from "../test/scanning";
import { createLogic, type Account, type Book } from ".";
import { WHOLE } from "./photo-part";
import type { Orientation, PhotoScaler } from "./ports";

function turnedBy(orientation: Orientation): ScanAnswer {
  return read({ number: 12, words: 150, orientation });
}

describe("the app turns a photo", () => {
  test.each([
    ["right", 3],
    ["bottom", 2],
    ["left", 1],
  ] as const)("SCAN-055 with its top at the %s it is turned by %i quarters and sent once", async (orientation, quarters) => {
    const page = await withPhoto(turnedBy(orientation));

    expect(page.scaler.parts.at(-1)).toEqual({ quarters, region: WHOLE });
    expect(page.sent).toHaveLength(2);
    expect(page.scanning.photos.value).toHaveLength(1);
    expect(idAt(page)).toBe(page.sent[1]?.id);
    expect(page.removed).toEqual([page.sent[0]?.id]);
    expect(page.scanning.photos.value[0]).toMatchObject({ turn: null, words: "200" });
  });

  test.each([
    ["is read turned", turnedBy("right")],
    ["is refused", refused("page_not_recognised")],
    ["is read without words", read({ number: 12, words: 0 })],
  ])("SCAN-055 SCAN-056 a turned photo that %s is dropped, and the first one is marked", async (_name, answer) => {
    const page = madeScanning();
    await settled();
    page.answers.push(SIDEWAYS, answer);
    page.scanning.add(PHOTO);
    await settled();

    expect(idAt(page)).toBe(page.sent[0]?.id);
    expect(page.scanning.photos.value).toMatchObject([{ turn: 1, tag: "turnTag" }]);
    expect(page.sent).toHaveLength(2);

    const next = madeScanning(page.device);
    await settled();
    expect(next.sent).toEqual([]);
    expect(next.scanning.photos.value).toMatchObject([{ id: page.sent[0]?.id, turn: 1 }]);
    expect(next.removed).toEqual([]);
  });

  test.each([
    ["the pages differ", read({ number: 12, words: 9, orientation: "left" }, { number: 13, words: 9 })],
    ["only a page without text is turned", read({ number: 12, words: 9 }, { words: 0, orientation: "left" })],
    ["no page has an orientation", UPRIGHT],
  ])("SCAN-055 nothing is turned where %s", async (_name, answer) => {
    const page = await withPhoto(answer);

    expect(page.sent).toHaveLength(1);
    expect(page.scanning.photos.value[0]?.turn).toBeNull();
  });

  test("SCAN-055 a photo that the reader turned is not turned again, and is told", async () => {
    const page = await withPhoto();
    page.answers.push(SIDEWAYS);
    page.scanning.selecting.start(idAt(page));
    page.scanning.selecting.turn();
    page.scanning.selecting.use();
    await settled();

    expect(page.sent).toHaveLength(2);
    expect(page.scanning.photos.value[0]?.turn).toBe(1);
  });

  test("SCAN-055 a region is turned with its frame", async () => {
    const page = await withPhoto();
    page.answers.push(SIDEWAYS);
    await useLeftHalf(page);

    expect(page.scaler.parts.at(-1)).toEqual({ quarters: 1, region: { left: 0, top: 0, width: 1, height: 0.5 } });
    expect(page.sent).toHaveLength(3);
    expect(page.scanning.photos.value).toHaveLength(1);
  });

  test.each([
    ["on the turned photo", UPRIGHT],
    ["on the first one again", turnedBy("right")],
  ])("SCAN-055 details that were opened while the photo was read stay open %s", async (_name, answer) => {
    const first = later<ScanAnswer>();
    const turned = later<ScanAnswer>();
    const page = madeScanning();
    await settled();
    page.answers.push(first.answer, turned.answer);
    page.scanning.add(PHOTO);
    await settled();
    page.scanning.open(idAt(page));

    first.give(SIDEWAYS);
    await settled();
    expect(page.scanning.opened.value?.busy).toBe(true);
    turned.give(answer);
    await settled();

    expect(page.scanning.opened.value?.id).toBe(idAt(page));
  });
});

describe("a photo that the reader has to turn", () => {
  const options = { turning: "reader" } as const;

  test("SCAN-056 nothing is sent, and the photo is marked and told", async () => {
    const page = await withPhoto(SIDEWAYS, options);

    expect(page.sent).toHaveLength(1);
    expect(page.scanning.photos.value[0]).toMatchObject({
      turn: 1,
      tag: "turnTag",
      mark: null,
      notes: [{ message: "turnPhotoNote" }],
    });
    expect(page.scanning.retakeNotice.value).toEqual({ message: "turnOne", values: { count: "1" } });
    expect(page.scanning.cameraNote.value).toEqual({ message: "turnHint", values: {} });
    expect(page.scanning.missingToAccept.value).toBeNull();
  });

  test("SCAN-056 several photos are told with their number, and a turn comes before a retake", async () => {
    const page = await withPhoto(SIDEWAYS, options);
    page.answers.push(SIDEWAYS);
    page.scanning.add(PHOTO);
    await settled();

    expect(page.scanning.retakeNotice.value).toEqual({ message: "turnSome", values: { count: "2" } });

    page.scanning.add(PHOTO);
    await settled();
    page.named.current = { toRetake: [{ scanId: idAt(page, 2), reason: "cut_off" }] };
    page.scanning.recount();
    await settled();

    expect(page.scanning.retakeNotice.value?.message).toBe("turnSome");
    expect(page.scanning.cameraNote.value?.message).toBe("turnHint");
  });

  test("SCAN-056 SCAN-021 a turned photo that is named to take again shows no retake, and keeping it ends both", async () => {
    const page = await withPhoto(SIDEWAYS, options);
    page.named.current = { toRetake: [{ scanId: idAt(page), reason: "cut_off" }] };
    page.scanning.recount();
    await settled();

    expect(page.scanning.photos.value[0]).toMatchObject({ mark: null, turn: 1, toRetake: null });
    expect(page.scanning.photos.value[0]?.notes.map(({ message }) => message)).toEqual(["turnPhotoNote"]);

    page.scanning.accept(idAt(page));
    expect(page.scanning.photos.value[0]).toMatchObject({ mark: null, turn: null });

    const next = madeScanning(page.device, options);
    next.named.current = page.named.current;
    await settled();
    next.scanning.recount();
    await settled();
    expect(next.scanning.photos.value[0]).toMatchObject({ mark: null, turn: null });
  });
});

const bookworm: Account = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "bookworm",
  role: "reader",
  bookLanguages: [],
  tier: "navigator",
  goals: ["comprehension"],
};
const fox: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };

/** The whole app on the fake core server, whose first photo shows a sideways page. */
function household(turnedToo: boolean) {
  const scheduler = fakeScheduler();
  const server = fakeCoreServer([bookworm], [fox]);
  server.holdSignIn(bookworm);
  const storage = fakeStorage();
  const photoStore = fakePhotoStore();
  const clock = fakeClock();
  const newId = fakeUuidSource();
  /** What reached the core server: the removals that it confirmed, and that the pages are complete. */
  const log: string[] = [];
  const scans: string[] = [];
  const holds = {
    first: later<undefined>(),
    isFirstHeld: false,
    region: later<undefined>(),
    /** Every text stands upright, and the second photo, a region, waits for its answer. */
    isRegion: false,
    isRemovalLost: false,
    removals: [] as string[],
  };
  const scan = server.scanPages;
  const remove = server.removeScan;
  const complete = server.requestAssessment;
  vi.spyOn(server, "scanPages").mockImplementation(async (...args) => {
    scans.push(args[1]);
    const nth = scans.length;
    if (nth === 1 && holds.isFirstHeld) {
      await holds.first.answer;
    }
    if (nth === 2 && holds.isRegion) {
      await holds.region.answer;
    }
    const answer = await scan(...args);
    const isSideways = !holds.isRegion && (nth === 1 || (turnedToo && nth === 2));
    return answer.kind === "confirmed" && isSideways
      ? { kind: "confirmed", data: { pages: answer.data.pages.map((page) => ({ ...page, orientation: "left" as const })) } }
      : answer;
  });
  vi.spyOn(server, "removeScan").mockImplementation(async (session, id) => {
    if (holds.isRemovalLost) {
      holds.isRemovalLost = false;
      return { kind: "unreachable" };
    }
    const answer = await remove(session, id);
    holds.removals.push(id);
    log.push("removed");
    return answer;
  });
  vi.spyOn(server, "requestAssessment").mockImplementation(async (...args) => {
    log.push("complete");
    return complete(...args);
  });
  const fake = fakePhotoScaler();
  const turned = { held: null as ReturnType<typeof later<undefined>> | null };
  const scaler: PhotoScaler = {
    scale: async (image, part) => {
      if (part !== undefined) {
        await turned.held?.answer;
      }
      return fake.scale(image, part);
    },
  };
  return {
    server,
    clock,
    log,
    scans,
    holds,
    turned,
    photoStore,
    waitOut: async () => {
      for (let round = 0; round < 10 && scheduler.delays().length > 0; round += 1) {
        scheduler.runNext();
        await settled();
      }
    },
    open: async () => {
      const history = fakeHistory("/");
      const logic = createLogic({
        api: server,
        covers: fakeCovers,
        photos: scaler,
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
      await logic.wake();
      await settled();
      return logic;
    },
  };
}

type Household = ReturnType<typeof household>;

/** A reading session with one photo that was taken, handed in at once. */
async function handedIn(made: Household, beforeHandIn: (app: Awaited<ReturnType<Household["open"]>>) => void = () => undefined) {
  const app = await made.open();
  app.bookmarks.start();
  made.clock.advance(20 * 60_000);
  await settled();
  app.reading.stop();
  await settled();
  app.scanning.add(pagePhoto());
  await settled();
  beforeHandIn(app);
  await settled();
  app.reading.markScanned(true);
  app.reading.markWordsDone(true);
  app.reading.changeDraft("A fox outwits a crow.");
  app.reading.submit();
  await settled();
  return app;
}

describe("the pages of a turned photo are complete", () => {
  test.each([
    ["and is kept", false, 2],
    ["and is dropped", true, 1],
  ])("SCAN-055 SCAN-053 where the turned photo is read %s, only after the removal", async (_name, turnedToo, id) => {
    const made = household(turnedToo);
    made.holds.isFirstHeld = true;
    await handedIn(made);
    made.holds.isRemovalLost = true;

    made.holds.first.give(undefined);
    await settled();
    expect(made.log).toEqual([]);
    await made.waitOut();

    expect(made.log).toEqual(["removed", "complete"]);
    expect(made.holds.removals).toEqual([made.scans[2 - id]]);
  });

  test("SCAN-055 SCAN-053 also after a reload that follows the answer to the first photo", async () => {
    const made = household(false);
    made.turned.held = later<undefined>();
    await handedIn(made);
    expect(made.log).toEqual([]);

    made.turned.held = null;
    await made.open();
    await made.waitOut();

    expect(made.log).toEqual(["removed", "complete"]);
  });

  test("SCAN-055 after Done the first photo stays stored until the turned one is, and a reload turns it again", async () => {
    const made = household(false);
    made.holds.isFirstHeld = true;
    const app = await handedIn(made);
    app.view.finishLater();
    made.turned.held = later<undefined>();

    made.holds.first.give(undefined);
    await settled();
    expect([...made.photoStore.records.keys()]).toEqual([made.scans[0]]);
    expect(made.log).toEqual([]);

    made.turned.held = null;
    await made.open();
    await made.waitOut();

    expect(made.log).toEqual(["removed", "complete"]);
    expect(made.photoStore.records.has(made.scans[0] ?? "")).toBe(false);
  });

  test("SCAN-055 after Done the record of the first photo goes only once the turned one is stored", async () => {
    const made = household(false);
    made.holds.isFirstHeld = true;
    const app = await handedIn(made);
    app.view.finishLater();
    const held = later<undefined>();
    made.turned.held = held;
    const writes: string[] = [];
    const put = made.photoStore.put;
    const drop = made.photoStore.delete;
    vi.spyOn(made.photoStore, "put").mockImplementation(async (record) => {
      writes.push(`put ${record.id}`);
      return put(record);
    });
    vi.spyOn(made.photoStore, "delete").mockImplementation(async (record) => {
      writes.push(`delete ${record}`);
      return drop(record);
    });

    made.holds.first.give(undefined);
    await settled();
    held.give(undefined);
    await settled();
    await made.waitOut();

    const first = made.scans[0] ?? "";
    const turned = made.scans[1] ?? "";
    expect(writes.indexOf(`put ${turned}`)).toBeGreaterThanOrEqual(0);
    expect(writes.indexOf(`delete ${first}`)).toBeGreaterThan(writes.indexOf(`put ${turned}`));
    expect(made.log).toEqual(["removed", "complete"]);
  });
});

describe("the pages of a region are complete", () => {
  test.each([
    ["at once", false],
    ["after a reload that follows the answer", true],
  ])("SCAN-053 ASM-013 a region answered after the hand-in: once, after the removal, %s", async (_name, isReloaded) => {
    const made = household(false);
    made.holds.isRegion = true;
    await handedIn(made, ({ scanning }) => {
      scanning.selecting.start(scanning.photos.value[0]?.id ?? "");
      scanning.selecting.moveCorner("bottomRight", 0.5, 1);
      scanning.selecting.use();
    });
    expect(made.log).toEqual([]);
    made.holds.isRemovalLost = true;

    made.holds.region.give(undefined);
    await settled();
    expect(made.log).toEqual([]);
    if (isReloaded) {
      await made.open();
    }
    await made.waitOut();

    // The page before the reload lives on in a test and repeats its removal, which changes nothing.
    expect(made.log.slice(0, 2)).toEqual(["removed", "complete"]);
    expect(made.log.filter((entry) => entry === "complete")).toHaveLength(1);
    expect(new Set(made.holds.removals)).toEqual(new Set([made.scans[0]]));
  });
});

test("SCAN-056 the first photo holds nothing back once a refused region of the turned one is removed", async () => {
  const page = madeScanning(keptDevice());
  await settled();
  const turned = later<ScanAnswer>();
  page.answers.push(SIDEWAYS, turned.answer, refused("page_not_recognised"));
  page.scanning.add(PHOTO);
  await settled();
  await useLeftHalf(page);
  turned.give(UPRIGHT);
  await settled();

  page.scanning.remove(idAt(page, 1));
  await settled();

  expect(page.scanning.photos.value).toMatchObject([{ id: page.sent[0]?.id, turn: 1 }]);
  expect(page.scanning.waitingSessions.value?.size).toBe(0);
  expect(await page.scanning.storedSessions()).toEqual([]);
});

test.each([
  ["a region of the turned one", false, false],
  ["a region that the reader also turned", true, false],
  ["a region that is answered only after a reload", false, true],
])("SCAN-055 the first photo is not turned another time after %s was refused", async (_name, isTurned, isReloaded) => {
  const page = madeScanning(keptDevice());
  await settled();
  page.answers.push(
    SIDEWAYS,
    later<ScanAnswer>().answer,
    isReloaded ? later<ScanAnswer>().answer : refused("page_not_recognised"),
  );
  page.scanning.add(PHOTO);
  await settled();
  page.scanning.selecting.start(idAt(page));
  if (isTurned) {
    page.scanning.selecting.turn();
  }
  page.scanning.selecting.moveCorner("bottomRight", 0.5, 1);
  page.scanning.selecting.use();
  await settled();
  let shown = page;
  if (isReloaded) {
    shown = madeScanning(page.device);
    shown.answers.push(refused("page_not_recognised"));
    await settled();
  }
  shown.scanning.remove(idAt(shown, 1));
  await settled();

  const next = madeScanning(page.device);
  await settled();

  expect(next.sent).toEqual([]);
  expect(next.removed).not.toContain(page.sent[0]?.id);
  expect(next.scanning.photos.value).toMatchObject([{ id: page.sent[0]?.id, turn: 1 }]);
});

test("SCAN-053 a region of the turned photo that cannot be cut leaves the turned one in its place", async () => {
  const fake = fakePhotoScaler();
  const scaler: PhotoScaler = {
    scale: async (image, part) => (part === undefined || part.region.width === 1 && part.region.height === 1 ? fake.scale(image, part) : null),
  };
  const page = madeScanning(keptDevice(), { scaler });
  await settled();
  page.answers.push(SIDEWAYS, later<ScanAnswer>().answer);
  page.scanning.add(PHOTO);
  await settled();
  await useLeftHalf(page);

  expect(page.scanning.photos.value.map(({ id, failed }) => [id, failed])).toEqual([
    [page.sent[1]?.id, false],
    [expect.anything(), true],
  ]);
});

test("SCAN-055 SCAN-004 a turned photo that was not sent yet is sent again after a reload", async () => {
  const page = madeScanning(keptDevice());
  await settled();
  page.answers.push(SIDEWAYS, later<ScanAnswer>().answer);
  page.scanning.add(PHOTO);
  await settled();

  const next = madeScanning(page.device);
  await settled();

  expect(next.sent.map(({ id }) => id)).toEqual([page.sent[1]?.id]);
  expect(next.scanning.photos.value).toHaveLength(1);
  expect(next.removed).toEqual([page.sent[0]?.id]);
});
