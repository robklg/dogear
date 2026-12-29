// A photo that is being read, and one that can still get a mark. The core server
// answers the count only when the test says so.
import { effect, signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { fakeClock, fakePhotoScaler, fakeScheduler, settled } from "../test/fakes";
import {
  HALF,
  keptDevice,
  later,
  PHOTO,
  read,
  refused,
  SESSION,
  SIDEWAYS,
  UNREACHABLE,
  UPRIGHT,
  type KeptDevice,
  type Named,
  type ScanAnswer,
} from "../test/scanning";
import type { DeviceReadingSession } from "./device-record";
import type { Answer, CodeOf, RecordedReadingSession } from "./ports";
import { createScanning, type PagePhoto } from "./scanning";

type CountAnswer = Answer<RecordedReadingSession>;

/** The identifier of `SESSION`. */
const SESSION_ID = "session-1";

/** A browser page on a device, with the counts that it waits for. */
function browser(device: KeptDevice = keptDevice(), turning?: "reader") {
  const session = signal<DeviceReadingSession>(SESSION);
  const aside = signal(new Set<string>());
  const unstopped = signal<ReadonlySet<string>>(new Set());
  const sender = signal<string | null>("account-1");
  const scheduler = fakeScheduler();
  const answers: (ScanAnswer | Promise<ScanAnswer>)[] = [];
  const counts: ((answer: CountAnswer) => void)[] = [];
  const named: { current: Named & { readonly notUsed?: readonly string[] } } = { current: { toRetake: [] } };
  const removals: Promise<Answer<undefined, CodeOf<"removeScan">>>[] = [];
  const scanning = createScanning({
    scheduler,
    api: {
      getReadingSession: async () =>
        new Promise<CountAnswer>((resolve) => {
          counts.push(resolve);
        }),
      scanPages: async () => answers.shift() ?? UPRIGHT,
      removeScan: async () => removals.shift() ?? { kind: "confirmed", data: undefined },
    },
    photos: fakePhotoScaler(),
    store: device.store,
    session,
    aside,
    unstopped,
    flush: async () => Promise.resolve(),
    sendAgain: () => false,
    newId: device.newId,
    clock: fakeClock(),
    account: signal<string | null>("account-1"),
    sender,
    onNotSignedIn: () => undefined,
    ...(turning === undefined ? {} : { turning }),
  });
  // Every value that the photos had.
  const seen: (readonly PagePhoto[])[] = [];
  effect(() => {
    seen.push(scanning.photos.value);
  });

  async function give(answer: CountAnswer): Promise<void> {
    counts.shift()?.(answer);
    await settled();
  }

  /** Answer the oldest count that is asked for with what the core server names now. */
  async function count(): Promise<void> {
    const { toRetake, pages, notUsed = [] } = named.current;
    await give({
      kind: "confirmed",
      data: {
        state: "awaiting_summary",
        wordsRead: 200,
        pagesRead: 1,
        photosToRetake: toRetake,
        photosNotUsed: notUsed,
        ...(pages === undefined ? {} : { photoPages: pages }),
      },
    });
  }

  async function add(answer: ScanAnswer | Promise<ScanAnswer> = UPRIGHT, image: Blob = PHOTO): Promise<void> {
    answers.push(answer);
    scanning.add(image);
    await settled();
  }

  /** Every count that is asked for, until none is. */
  async function countAll(): Promise<void> {
    while (counts.length > 0) {
      await count();
    }
  }

  const photo = (place = 0): PagePhoto => {
    const found = scanning.photos.value[place];
    if (found === undefined) {
      throw new Error(`no photo at ${String(place)}`);
    }
    return found;
  };
  /** The values that the photo at this place had since the mark in `seen`. */
  const since = (mark: number, place = 0): readonly PagePhoto[] =>
    seen.slice(mark).flatMap((photos) => photos.slice(place, place + 1));

  return {
    scanning,
    session,
    aside,
    unstopped,
    sender,
    scheduler,
    answers,
    counts,
    named,
    removals,
    seen,
    since,
    photo,
    add,
    give,
    count,
    countAll,
  };
}

type Browser = ReturnType<typeof browser>;

async function started(device?: KeptDevice, turning?: "reader"): Promise<Browser> {
  const page = browser(device, turning);
  await settled();
  return page;
}

/** A page with photos of these page numbers, all judged. */
async function judged(...numbers: readonly number[]): Promise<Browser> {
  const page = await started();
  for (const number of numbers) {
    await page.add(read({ number, words: 100 }));
    await page.countAll();
  }
  return page;
}

/** What the thumbnail is told of: whether it is being read, its tag and whether it can still change. */
function stateOf({ busy, tag, isProvisional }: PagePhoto): string {
  if (busy) {
    return isProvisional ? "busy and provisional" : "busy";
  }
  return `${tag ?? "none"}${isProvisional ? " provisional" : ""}`;
}

const states = (page: Browser): readonly string[] => page.scanning.photos.value.map(stateOf);
const toRetake = (nth: number) => [{ scanId: `00000000-0000-4000-8000-00000000000${String(nth)}`, reason: "cut_off" as const }];

/** A mark that a selected region can get too. */
const unreadable = (nth: number) => toRetake(nth).map((named) => ({ ...named, reason: "unreadable" as const }));

/** Nothing of what was read, and no mark. */
function expectNothingTold(photo: PagePhoto): void {
  expect(photo).toMatchObject({
    busy: true,
    tag: null,
    mark: null,
    turn: null,
    notes: [],
    numbers: "",
    words: "",
    pagesLine: null,
    message: "pageSending",
    needsRetake: false,
  });
}

describe("a photo that is being read", () => {
  test("SCAN-065 it is busy until the count after its answer, and its tag and mark come in one change", async () => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };

    await page.add();
    expectNothingTold(page.photo());
    await page.count();

    expect(page.photo()).toMatchObject({ busy: false, tag: "retakeTag", mark: "retakeCutOff" });
    expect(page.since(0).filter((photo) => photo.tag !== null && photo.mark === null)).toEqual([]);
  });

  test("SCAN-065 a count that was asked for before the answer ends nothing", async () => {
    const page = await started();
    await page.add();
    const answer = later<ScanAnswer>();
    await page.add(answer.answer);
    answer.give(read({ number: 13, words: 100 }));
    await settled();

    await page.count();

    expect(states(page)).toEqual(["busy", "busy"]);
    await page.countAll();
    expect(states(page)).toEqual(["pageTag", "pageTag"]);
  });

  test("SCAN-065 of two photos whose answers come in the other order, each shows its own state", async () => {
    const page = await started();
    const first = later<ScanAnswer>();
    await page.add(first.answer);
    await page.add(read({ number: 13, words: 100 }));

    expect(states(page)).toEqual(["busy", "busy"]);
    await page.count();
    expect(states(page)).toEqual(["busy", "pageTag provisional"]);

    first.give(UPRIGHT);
    await settled();
    expect(states(page)).toEqual(["busy", "pageTag provisional"]);
    await page.countAll();
    expect(states(page)).toEqual(["pageTag", "pageTag"]);
  });

  test("SCAN-065 a photo without a page and one that cannot be made smaller show their failure at once", async () => {
    const page = await started();

    await page.add(refused("page_not_recognised"));
    await page.add(UPRIGHT, new Blob(["text"], { type: "text/plain" }));

    expect(states(page)).toEqual(["failedTag", "failedTag"]);
    expect(page.counts).toEqual([]);
  });

  test("SCAN-065 a count that is refused leaves the photo with its tag", async () => {
    const page = await started();
    await page.add();

    await page.give({ kind: "rejected", code: "reading_session_not_stopped" });

    expect(states(page)).toEqual(["pageTag"]);
  });

  test("SCAN-065 a photo that stands sideways is busy until its turned photo is judged", async () => {
    const page = await started();

    await page.add(SIDEWAYS);
    await page.countAll();

    expect(states(page)).toEqual(["pageTag"]);
    expect(page.since(0).slice(0, -1).filter((photo) => !photo.busy)).toEqual([]);
  });

  test("SCAN-065 SCAN-056 a photo that the app does not turn is told to be turned once its marks are there", async () => {
    const page = await started(undefined, "reader");

    await page.add(SIDEWAYS);
    expectNothingTold(page.photo());
    expect(page.scanning.retakeNotice.value).toBeNull();
    await page.count();

    expect(page.photo().turn).not.toBeNull();
    expect(page.scanning.retakeNotice.value?.message).toBe("turnOne");
  });

  test("SCAN-065 a region that takes the place of a read photo is busy in the same thumbnail", async () => {
    const page = await judged(12);
    const thumbnail = page.photo().thumbnailId;

    page.scanning.selecting.start(page.photo().id);
    page.scanning.selecting.moveCorner("bottomRight", HALF.width, 1);
    page.scanning.selecting.use();
    await settled();

    expect(page.scanning.photos.value.map((photo) => [photo.thumbnailId, photo.busy])).toEqual([[thumbnail, true]]);
    await page.countAll();
    expect(states(page)).toEqual(["pageTag"]);
  });

  const selectRegion = (page: Browser): void => {
    page.scanning.selecting.start(page.photo().id);
    page.scanning.selecting.moveCorner("bottomRight", HALF.width, 1);
    page.scanning.selecting.use();
  };

  test.each<[string, () => Promise<Browser>, (page: Browser) => Promise<void>]>([
    ["a region", async () => judged(12), async (page) => { selectRegion(page); await settled(); }],
    ["a turned photo", async () => started(), async (page) => page.add(SIDEWAYS)],
  ])("SCAN-065 %s that replaces a read photo is busy until the count after the removal", async (_what, made, take) => {
    const page = await made();
    const removal = later<Answer<undefined, CodeOf<"removeScan">>>();
    page.removals.push(removal.answer);
    const mark = page.seen.length;

    await take(page);
    await page.countAll();
    expect(states(page)).toEqual(["busy"]);
    page.named.current = { toRetake: unreadable(2) };
    removal.give({ kind: "confirmed", data: undefined });
    await settled();
    expect(states(page)).toEqual(["busy"]);
    await page.countAll();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => !photo.busy && photo.mark === null)).toEqual([]);
  });

  test("SCAN-066 a photo whose replaced photo cannot be removed is provisional until it is judged", async () => {
    const page = await judged(12);
    page.removals.push(Promise.resolve(UNREACHABLE));

    selectRegion(page);
    await settled();
    await page.countAll();
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.named.current = { toRetake: unreadable(2) };
    const mark = page.seen.length;
    page.scheduler.runNext();
    await settled();
    await page.countAll();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => photo.busy)).toEqual([]);
  });

  test("SCAN-065 a region of a photo that is being sent is busy until the count after that photo's removal", async () => {
    const page = await started();
    const first = later<ScanAnswer>();
    const removal = later<Answer<undefined, CodeOf<"removeScan">>>();
    page.removals.push(removal.answer);
    await page.add(first.answer);
    const mark = page.seen.length;

    selectRegion(page);
    await settled();
    first.give(UPRIGHT);
    await settled();
    await page.countAll();
    expect(states(page)).toEqual(["busy"]);
    page.named.current = { toRetake: unreadable(2) };
    removal.give({ kind: "confirmed", data: undefined });
    await settled();
    await page.countAll();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => !photo.busy && photo.mark === null)).toEqual([]);
  });

  test("SCAN-066 a region of a photo whose answer was lost is provisional until that photo is removed", async () => {
    const page = await started();
    await page.add(UNREACHABLE);
    page.removals.push(Promise.resolve(UNREACHABLE));
    const mark = page.seen.length;

    selectRegion(page);
    await settled();
    await page.countAll();
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.named.current = { toRetake: unreadable(2) };
    page.scheduler.runNext();
    await settled();
    await page.countAll();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => stateOf(photo) === "pageTag")).toEqual([]);
  });

  test("SCAN-065 a removed photo that turns out to show no page keeps no other photo waiting", async () => {
    const page = await started();
    const gone = later<ScanAnswer>();
    await page.add(gone.answer);
    page.scanning.remove(page.photo().id);
    await page.add();
    await page.countAll();
    expect(states(page)).toEqual(["busy"]);
    page.removals.push(Promise.resolve(UNREACHABLE));

    gone.give(refused("page_not_recognised"));
    await settled();

    expect(states(page)).toEqual(["pageTag"]);
    expect(page.counts).toEqual([]);
  });

  type RemoveAnswer = Promise<Answer<undefined, CodeOf<"removeScan">>>;

  test.each<[string, (page: Browser, device: KeptDevice, removal: RemoveAnswer) => Browser]>([
    [
      "after a reload",
      (_page, device, removal) => {
        const next = browser(device);
        // Before the stored removal is read and sent.
        next.removals.push(removal);
        return next;
      },
    ],
    [
      "when the reading session is opened again",
      (page, _device, removal) => {
        page.removals.push(removal);
        page.aside.value = new Set([SESSION_ID]);
        page.session.value = { ...SESSION, kind: "awaitingSummary", id: "session-2" } as DeviceReadingSession;
        page.session.value = SESSION;
        page.aside.value = new Set<string>();
        page.scheduler.runNext();
        return page;
      },
    ],
  ])("SCAN-066 %s, a photo is provisional while a replaced photo is still to be removed", async (_when, reopen) => {
    const device = keptDevice();
    const before = await started(device);
    await before.add();
    await before.countAll();
    const removal = later<Answer<undefined, CodeOf<"removeScan">>>();
    // The first attempt gets no answer; the reload sends it again.
    before.removals.push(Promise.resolve(UNREACHABLE));
    selectRegion(before);
    await settled();
    await before.countAll();

    const page = reopen(before, device, removal.answer);
    await settled();
    const mark = page.seen.length;
    page.scanning.recount();
    await settled();
    await page.countAll();
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.named.current = { toRetake: unreadable(2) };
    removal.give({ kind: "confirmed", data: undefined });
    await settled();
    await page.countAll();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => stateOf(photo) === "pageTag")).toEqual([]);
  });

  test.each<[string, (page: Browser) => Promise<void>]>([
    ["is answered with not signed in", async (page) => page.give({ kind: "notSignedIn" })],
    ["is cut off by the end of the sign-in", async () => Promise.resolve()],
  ])("SCAN-065 a photo whose count %s is not veiled again", async (_how, lose) => {
    const page = await started();
    await page.add();
    expect(states(page)).toEqual(["busy"]);

    await lose(page);
    page.sender.value = null;
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.sender.value = "account-1";
    await settled();
    expect(states(page)).toEqual(["pageTag provisional"]);
    await page.countAll();

    expect(states(page)).toEqual(["pageTag"]);
  });

  test("SCAN-065 a photo that is answered after a failed count is busy until its own count", async () => {
    const page = await started();
    await page.add();
    await page.give(UNREACHABLE);
    page.named.current = { toRetake: toRetake(2) };
    const mark = page.seen.length;

    await page.add(read({ number: 13, words: 100 }));
    expect(states(page)).toEqual(["pageTag provisional", "busy"]);
    await page.countAll();

    expect(states(page)).toEqual(["pageTag", "retakeTag"]);
    expect(page.since(mark, 1).filter((photo) => !photo.busy && photo.mark === null)).toEqual([]);
  });

  test("SCAN-065 a photo whose sending failed says so, is busy during the next attempt and stays awaited", async () => {
    const page = await started();
    await page.add(UNREACHABLE);
    expect(page.photo()).toMatchObject({ busy: false, message: "pageNotSent", isAwaited: true });

    const answer = later<ScanAnswer>();
    page.answers.push(answer.answer);
    page.scheduler.runNext();
    await settled();
    expect(page.photo()).toMatchObject({ busy: true, isAwaited: true });
    answer.give(UPRIGHT);
    await settled();

    expect(page.photo()).toMatchObject({ busy: true, isAwaited: false });
    await page.countAll();
    expect(page.photo()).toMatchObject({ busy: false, isAwaited: false, tag: "pageTag" });
  });

  test("SCAN-008 while only the marks are awaited, the counts of the reading session are as before", async () => {
    const page = await started();

    await page.add();

    const { sending, words, pages, lastPage } = page.scanning;
    expect([sending.value, words.value, pages.value, lastPage.value]).toEqual([false, 200, 1, 12]);
  });
});

describe("a photo that can still get a mark", () => {
  test("SCAN-066 while the core server cannot be reached for the count, the photo is provisional", async () => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };
    await page.add();

    await page.give(UNREACHABLE);
    expect(states(page)).toEqual(["pageTag provisional"]);
    const mark = page.seen.length;
    page.scheduler.runNext();
    await settled();
    expect(states(page)).toEqual(["pageTag provisional"]);
    await page.count();

    expect(states(page)).toEqual(["retakeTag"]);
    expect(page.since(mark).filter((photo) => photo.busy)).toEqual([]);
  });

  test("SCAN-066 a photo whose marks cannot be asked for is provisional", async () => {
    const page = await started();
    await page.add();

    page.sender.value = null;

    expect(states(page)).toEqual(["pageTag provisional"]);
  });

  test("SCAN-066 after a reload a read photo is provisional and never busy until the first count", async () => {
    const device = keptDevice();
    const before = await started(device);
    await before.add();
    await before.countAll();

    const page = await started(device);
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.scanning.recount();
    await settled();
    expect(states(page)).toEqual(["pageTag provisional"]);
    await page.give(UNREACHABLE);
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.scheduler.runNext();
    await settled();
    await page.count();

    expect(states(page)).toEqual(["pageTag"]);
    expect(page.since(0).filter((photo) => photo.busy)).toEqual([]);
  });

  test("SCAN-066 a reading session that is opened again is provisional until its count is there", async () => {
    const page = await judged(12);
    const mark = page.seen.length;

    page.aside.value = new Set([SESSION_ID]);
    page.session.value = { ...SESSION, kind: "awaitingSummary", id: "session-2" } as DeviceReadingSession;
    page.session.value = SESSION;
    page.aside.value = new Set<string>();
    expect(states(page)).toEqual(["pageTag provisional"]);
    page.scanning.recount();
    await settled();
    await page.countAll();

    expect(states(page)).toEqual(["pageTag"]);
    expect(page.since(mark).filter((photo) => photo.busy)).toEqual([]);
  });

  test("SCAN-066 the last photo is provisional from the next photo until the marks after its answer", async () => {
    const page = await judged(11, 12);
    const answer = later<ScanAnswer>();
    page.named.current = { toRetake: toRetake(2) };
    const mark = page.seen.length;

    await page.add(answer.answer);
    expect(states(page)).toEqual(["pageTag provisional", "pageTag provisional", "busy"]);
    answer.give(read({ number: 13, words: 100 }));
    await settled();
    expect(states(page)).toEqual(["pageTag provisional", "pageTag provisional", "busy"]);
    await page.countAll();

    expect(states(page)).toEqual(["pageTag", "retakeTag", "pageTag"]);
    expect(page.since(mark, 1).filter((photo) => stateOf(photo) === "pageTag")).toEqual([]);
  });

  test("SCAN-066 the last photo with text stays provisional where a picture page follows it", async () => {
    const page = await started();
    for (const answer of [read({ number: 11, words: 100 }), read({ number: 12, words: 100 }), read({ words: 0 })]) {
      await page.add(answer);
      await page.countAll();
    }
    page.named.current = { toRetake: toRetake(2) };
    const mark = page.seen.length;

    await page.add(read({ number: 14, words: 100 }));
    expect(states(page)[1]).toBe("pageTag provisional");
    expect(states(page)[2]).not.toContain("provisional");
    await page.countAll();

    expect(states(page)[1]).toBe("retakeTag");
    expect(page.since(mark, 1).filter((photo) => stateOf(photo) === "pageTag")).toEqual([]);
  });

  test("SCAN-066 a photo that was judged is never busy again", async () => {
    const page = await judged(11);
    const mark = page.seen.length;

    await page.add(read({ number: 12, words: 100 }));
    await page.countAll();
    page.scanning.remove(page.photo(1).id);
    await settled();
    await page.countAll();
    page.scanning.recount();
    await settled();
    await page.countAll();
    page.unstopped.value = new Set([SESSION_ID]);
    await settled();
    page.unstopped.value = new Set();
    await settled();
    await page.countAll();

    expect(page.since(mark).filter((photo) => photo.busy)).toEqual([]);
    expect(states(page)).toEqual(["pageTag"]);
  });

  test("SCAN-021 a marked photo keeps its mark through every step of a next photo", async () => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };
    await page.add();
    await page.countAll();
    const mark = page.seen.length;

    await page.add(read({ number: 13, words: 100 }));
    expect(states(page)).toEqual(["retakeTag", "busy"]);
    await page.countAll();

    expect(page.since(mark).filter((photo) => photo.mark === null)).toEqual([]);
  });

  test("SCAN-021 SCAN-066 a photo that is taken again is provisional until its retake is judged", async () => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };
    await page.add();
    await page.countAll();
    const answer = later<ScanAnswer>();
    page.answers.push(answer.answer);
    const mark = page.seen.length;

    page.scanning.retake(page.photo().id);
    page.scanning.add(PHOTO);
    await settled();
    expect(states(page)).toEqual(["pageTag provisional", "busy"]);
    page.named.current = { toRetake: [] };
    answer.give(UPRIGHT);
    await settled();
    expect(states(page)).toEqual(["pageTag provisional", "busy"]);
    await page.countAll();

    expect(states(page)).toEqual(["pageTag", "pageTag"]);
    // The mark does not come back between the answer of the retake and its marks.
    expect(page.since(mark).filter((photo) => photo.mark !== null)).toEqual([]);
  });

  test.each<[string, (page: Browser, give: (answer: ScanAnswer) => void) => void]>([
    ["refused", (_page, give) => { give(refused("page_not_recognised")); }],
    ["removed", (page) => { page.scanning.remove(page.photo(1).id); }],
  ])("SCAN-021 SCAN-066 a photo is marked again when its retake is %s", async (_how, end) => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };
    await page.add();
    await page.countAll();
    const answer = later<ScanAnswer>();
    page.answers.push(answer.answer);
    page.scanning.retake(page.photo().id);
    page.scanning.add(PHOTO);
    await settled();

    end(page, answer.give);
    await settled();
    await page.countAll();

    expect(states(page)[0]).toBe("retakeTag");
  });

  test("SCAN-021 a photo that the reader called fine is not provisional", async () => {
    const page = await started();
    page.named.current = { toRetake: toRetake(1) };
    await page.add();
    await page.countAll();
    page.scanning.accept(page.photo().id);

    await page.add(read({ number: 13, words: 100 }));

    expect(states(page)).toEqual(["pageTag", "busy"]);
  });

  test("SCAN-065 SCAN-066 no photo is ever both being read and provisional", async () => {
    const page = await judged(11);
    page.named.current = { toRetake: toRetake(2) };
    await page.add(UNREACHABLE);
    page.scheduler.runNext();
    await settled();
    await page.give(UNREACHABLE);
    await page.add(read({ number: 13, words: 100 }));
    page.scheduler.runNext();
    await settled();
    await page.countAll();
    page.scanning.retake(page.photo(1).id);
    await page.add(read({ number: 12, words: 100 }));
    await page.countAll();

    expect(page.seen.flat().filter((photo) => photo.busy && photo.isProvisional)).toEqual([]);
  });
});
