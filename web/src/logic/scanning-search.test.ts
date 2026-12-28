// A search over short sequences of events: what a reader does with a photo and
// its regions, what the core server answers and a reload, in each order.
import { expect, test } from "vitest";

import { fakePhotoScaler, fakePhotoStore, fakeUuidSource, settled } from "../test/fakes";
import {
  idAt,
  later,
  LEFT,
  madeScanning,
  PHOTO,
  read,
  refused,
  SESSION,
  SIDEWAYS,
  UPRIGHT,
  type KeptDevice,
  type MadeScanning,
  type ScanAnswer,
} from "../test/scanning";
import type { DeviceReadingSession } from "./device-record";
import type { PhotoPart, PhotoScaler, StoredPhoto } from "./ports";

const DIFFERENT = read({ number: 12, words: 200 }, { number: 13, words: 200, orientation: "left" });
const REFUSED = refused("page_not_recognised");
const ANSWERS = { upright: UPRIGHT, sideways: SIDEWAYS, different: DIFFERENT, refused: REFUSED } as const;

/** The reading session of the photos while its timer runs again. */
const READING: DeviceReadingSession = {
  kind: "reading",
  id: "session-1",
  bookId: "book-1",
  startedAt: "2026-03-14T16:00:00.000Z",
};

/** More answers than a sequence has photos. */
const MOST_SENT = 20;

interface Pending {
  readonly id: string;
  readonly give: (answer: ScanAnswer) => void;
}

/** One device with one photo, the core server that answers when a sequence says so, and what became of both. */
class World {
  private readonly device: KeptDevice;
  private readonly records = fakePhotoStore();
  private page: MadeScanning;
  private answers: ReturnType<typeof later<ScanAnswer>>[] = [];
  private answered = new Set<string>();
  /** The photos that the core server read, with its answer. */
  private readonly read = new Map<string, ScanAnswer>();
  /** The cuts that a sequence decides later, by their part. */
  private readonly cuts = new Map<string, ReturnType<typeof later<boolean>>>();
  private regions = 0;
  /** For each photo, the one that it was made from. */
  private readonly madeFrom = new Map<string, string>();
  /** For each photo, the turned ones that the app made of it. */
  private readonly turns = new Map<string, Set<string>>();
  private readonly turnedByApp = new Set<string>();
  /** The photos that showed at some moment, and the last one in each thumbnail. */
  private readonly seen = new Set<string>();
  private readonly inThumbnail = new Map<string, string>();
  private readonly replacements = new Map<string, Set<string>>();
  private readonly byReader = new Set<string>();
  private readonly removedByReader = new Set<string>();
  private isHandedIn = false;
  /** Whether the reader reads on, so that the timer runs. */
  private isReadingOn = false;
  /** The requests of the page when the pages were told to be complete, or null before that. */
  private told: number | null = null;
  readonly problems: string[] = [];

  constructor() {
    const { records } = this;
    this.device = {
      newId: fakeUuidSource(),
      store: {
        ...records,
        put: async (record) => {
          this.check(record);
          return records.put(record);
        },
      },
    };
    this.page = this.opened();
  }

  private opened(): MadeScanning {
    const fake = fakePhotoScaler();
    const scaler: PhotoScaler = {
      scale: async (image, part) => {
        const isCut = part === undefined || ((await this.cuts.get(JSON.stringify(part))?.answer) ?? true);
        return isCut ? fake.scale(image, part) : null;
      },
    };
    const page = madeScanning(this.device, { turning: "itself", scaler });
    this.answers = Array.from({ length: MOST_SENT }, () => later<ScanAnswer>());
    page.answers.push(...this.answers.map(async ({ answer }) => answer));
    this.answered = new Set();
    this.told = null;
    if (this.isHandedIn) {
      page.session.value = LEFT;
    } else if (this.isReadingOn) {
      page.session.value = READING;
    }
    page.scanning.waitingSessions.subscribe((waiting) => {
      if (this.isHandedIn && waiting?.size === 0) {
        this.told ??= page.sent.length + page.removed.length;
      }
    });
    return page;
  }

  async start(): Promise<void> {
    await settled();
    this.page.scanning.add(PHOTO);
    await settled();
    this.follow();
  }

  /** What each write to the store says of the photos that the app turns and removes. */
  private check(record: StoredPhoto): void {
    if (record.kind === "photo") {
      if (record.replaces === undefined) {
        return;
      }
      const { id, replaces } = record;
      this.replacements.set(replaces, new Set([...(this.replacements.get(replaces) ?? []), id]));
      if (record.turning === "app" && !this.turnedByApp.has(id)) {
        this.turnedByApp.add(id);
        this.madeFrom.set(id, replaces);
        const turns = new Set([...(this.turns.get(replaces) ?? []), id]);
        this.turns.set(replaces, turns);
        if (turns.size > 1) {
          this.problems.push("SCAN-055 the app turned a photo twice");
        }
      }
      return;
    }
    const before = this.records.records.get(record.id);
    const wasRead = before?.kind === "photo" && before.outcome.kind === "read";
    const isReplaced = [...(this.replacements.get(record.id) ?? [])].some((id) => this.read.has(id));
    if (wasRead && !isReplaced && !this.removedByReader.has(record.id)) {
      this.problems.push("SCAN-053 a photo that was read is removed before one that replaces it is read");
    }
  }

  private pending(): readonly Pending[] {
    return this.page.sent.flatMap(({ id }, place) => {
      const answer = this.answers[place];
      return answer === undefined || this.answered.has(id) ? [] : [{ id, give: answer.give }];
    });
  }

  private answer({ id, give }: Pending, answer: ScanAnswer): void {
    this.answered.add(id);
    if (answer.kind === "confirmed") {
      this.read.set(id, answer);
    }
    give(answer);
  }

  private failedPlace(): number {
    return this.page.scanning.photos.value.findIndex((photo) => photo.failed);
  }

  /** The photo and each one that it was made from, at any remove. */
  private lineOf(id: string): readonly string[] {
    const line = [id];
    for (let at = this.madeFrom.get(id); at !== undefined; at = this.madeFrom.get(at)) {
      line.push(at);
    }
    return line;
  }

  /** The reader removes the last of several photos that show and did not fail. What another one was made from stays. */
  private removeOneOfSeveral(): boolean {
    const shown = this.page.scanning.photos.value.filter((photo) => !photo.failed).map((photo) => photo.id);
    const last = shown.pop();
    if (last === undefined || shown.length === 0) {
      return false;
    }
    const stays = new Set(shown.flatMap((id) => this.lineOf(id)));
    for (const id of this.lineOf(last).filter((each) => !stays.has(each))) {
      this.removedByReader.add(id);
    }
    this.page.scanning.remove(last);
    return true;
  }

  private shownPlace(): number {
    return this.page.scanning.photos.value.findIndex((photo) => !photo.failed);
  }

  private use(place: number, isTurned: boolean, isHeld: boolean): boolean {
    const id = idAt(this.page, place);
    const { selecting } = this.page.scanning;
    selecting.start(id);
    if (selecting.selected.value === null) {
      return false;
    }
    if (isTurned) {
      selecting.turn();
    }
    // Each region has a width of its own, so that its cut is known by its part.
    this.regions += 1;
    selecting.moveCorner("topLeft", 0, 0);
    selecting.moveCorner("bottomRight", 0.9 - this.regions / 100, 1);
    const region = selecting.selected.value.region;
    const before = new Set(this.page.scanning.photos.value.map((photo) => photo.id));
    if (isHeld) {
      for (const quarters of [0, 1, 2, 3] as const) {
        const part: PhotoPart = { quarters, region };
        this.cuts.set(JSON.stringify(part), later<boolean>());
      }
    }
    selecting.use();
    for (const photo of this.page.scanning.photos.value) {
      if (!before.has(photo.id)) {
        this.madeFrom.set(photo.id, id);
        if (isTurned) {
          this.byReader.add(photo.id);
        }
      }
    }
    return true;
  }

  private cut(isDone: boolean): boolean {
    const isHeld = this.cuts.size > 0;
    for (const { give } of this.cuts.values()) {
      give(isDone);
    }
    this.cuts.clear();
    return isHeld;
  }

  /** Let an event happen. False: it cannot happen here. */
  private happens(event: Event): boolean {
    const { scanning } = this.page;
    // The photos are not at hand any more once the summary is handed in.
    const mayChange = !this.isHandedIn;
    switch (event) {
      case "upright":
      case "sideways":
      case "different":
      case "refused": {
        const [first] = this.pending();
        if (first !== undefined) {
          this.answer(first, ANSWERS[event]);
        }
        return first !== undefined;
      }
      case "last upright":
      case "last sideways":
      case "last refused": {
        const pending = this.pending();
        const last = pending.at(-1);
        if (last === undefined || pending.length === 1) {
          return false;
        }
        this.answer(last, event === "last upright" ? UPRIGHT : event === "last sideways" ? SIDEWAYS : REFUSED);
        return true;
      }
      case "region":
      case "region held":
        return mayChange && this.shownPlace() >= 0 && this.use(this.shownPlace(), false, event === "region held");
      case "region of the failed":
        return mayChange && this.failedPlace() >= 0 && this.use(this.failedPlace(), false, false);
      case "turn by hand":
        return mayChange && this.shownPlace() >= 0 && this.use(this.shownPlace(), true, false);
      case "cut":
        return this.cut(true);
      case "cut fails":
        return this.cut(false);
      case "remove the failed": {
        const place = this.failedPlace();
        if (!mayChange || place < 0) {
          return false;
        }
        this.removedByReader.add(idAt(this.page, place));
        scanning.remove(idAt(this.page, place));
        return true;
      }
      case "remove one of several":
        return mayChange && this.removeOneOfSeveral();
      case "read on or stop":
        if (this.isHandedIn) {
          return false;
        }
        this.isReadingOn = !this.isReadingOn;
        this.page.session.value = this.isReadingOn ? READING : SESSION;
        return true;
      case "reload":
        this.cuts.clear();
        this.page = this.opened();
        return true;
      case "hand in": {
        if (this.isHandedIn) {
          return false;
        }
        this.isHandedIn = true;
        if (scanning.waitingSessions.value?.size === 0) {
          this.told = this.page.sent.length + this.page.removed.length;
        }
        this.page.session.value = LEFT;
        return true;
      }
    }
  }

  async after(event: Event): Promise<boolean> {
    if (!this.happens(event)) {
      return false;
    }
    await settled();
    await this.examine();
    return true;
  }

  private isOfReaderOrTurned(id: string): boolean {
    return this.lineOf(id).some((at) => this.byReader.has(at) || this.turns.has(at));
  }

  /** A new photo in a thumbnail was made from the one before it. A turned photo that waits for its cut is not stored. */
  private follow(): void {
    for (const { id, thumbnailId } of this.page.scanning.photos.value) {
      const before = this.inThumbnail.get(thumbnailId);
      if (before !== undefined && !this.seen.has(id) && !this.madeFrom.has(id)) {
        this.madeFrom.set(id, before);
      }
      this.seen.add(id);
      this.inThumbnail.set(thumbnailId, id);
    }
  }

  private async examine(): Promise<void> {
    this.follow();
    const { scanning, sent, removed } = this.page;
    if (this.told !== null && sent.length + removed.length > this.told) {
      this.problems.push("SCAN-053 SCAN-056 a photo is sent or removed after the pages were told to be complete");
    }
    const thumbnails = scanning.photos.value.map((photo) => photo.thumbnailId);
    if (new Set(thumbnails).size < thumbnails.length) {
      this.problems.push("SCAN-052 two photos have one thumbnail");
    }
    const shown = new Set(scanning.photos.value.filter((photo) => !photo.failed).map((photo) => photo.id));
    if ([...shown].some((id) => this.lineOf(id).some((from) => from !== id && shown.has(from)))) {
      this.problems.push("SCAN-052 a photo shows beside the one that was made in its place");
    }
    if (scanning.waitingSessions.value?.size !== 0) {
      return;
    }
    if (scanning.photos.value.some(({ id, turn }) => turn !== null && !this.isOfReaderOrTurned(id))) {
      this.problems.push("SCAN-055 nothing waits, and the app has not turned a photo that it can turn");
    }
    const store = fakePhotoStore();
    for (const record of this.records.records.values()) {
      void store.put(record);
    }
    // A page that starts now holds the identifiers of this one, so it makes others.
    let made = 0;
    const next = madeScanning(
      {
        store,
        newId: () => {
          made += 1;
          return `after-the-reload-${String(made)}`;
        },
      },
      { turning: "itself" },
    );
    if (this.isHandedIn) {
      next.session.value = LEFT;
    }
    const [waitingInStore] = await Promise.all([scanning.storedSessions(), settled()]);
    if (waitingInStore.length > 0) {
      this.problems.push("SCAN-056 a photo in the store holds the reader back where nothing waits");
    }
    if (next.sent.length + next.removed.length > 0) {
      this.problems.push("SCAN-053 SCAN-055 nothing waits, and a reload sends or removes a photo");
    }
  }

  counts(): Pick<Ran, "shown" | "good" | "sent"> {
    const photos = this.page.scanning.photos.value;
    return { shown: photos.length, good: photos.filter((photo) => !photo.failed).length, sent: this.page.sent.length };
  }

  /** Every answer comes in the end: nothing waits then. */
  async end(): Promise<void> {
    for (let round = 0; round < MOST_SENT; round += 1) {
      const pending = this.pending();
      if (!this.cut(true) && pending.length === 0) {
        break;
      }
      for (const each of pending) {
        this.answer(each, UPRIGHT);
      }
      await settled();
    }
    await this.examine();
    if (this.page.scanning.waitingSessions.value?.size !== 0) {
      this.problems.push("SCAN-056 a photo holds the reader back for good");
    }
  }
}

const EVENTS = [
  "upright",
  "sideways",
  "different",
  "refused",
  "last upright",
  "last sideways",
  "last refused",
  "region",
  "region held",
  "region of the failed",
  "turn by hand",
  "cut",
  "cut fails",
  "remove the failed",
  "remove one of several",
  "read on or stop",
  "reload",
  "hand in",
] as const;
type Event = (typeof EVENTS)[number];

interface Ran {
  readonly events: readonly Event[];
  readonly problems: readonly string[];
  /** How many photos show in the end, how many of them did not fail, and how many the last page sent. */
  readonly shown: number;
  readonly good: number;
  readonly sent: number;
}

/** The sequence with its problems, or null where an event of it cannot happen. */
async function ran(events: readonly Event[]): Promise<Ran | null> {
  const world = new World();
  await world.start();
  for (const event of events) {
    if (!(await world.after(event))) {
      return null;
    }
  }
  await world.end();
  return { events, problems: [...new Set(world.problems)], ...world.counts() };
}

/** The sequences by which each of these can go on, all at once: a sequence mostly waits. */
async function longer(sequences: readonly (readonly Event[])[]): Promise<readonly Ran[]> {
  const all = sequences.flatMap((events) => EVENTS.map((event) => [...events, event]));
  return (await Promise.all(all.map(ran))).filter((each) => each !== null);
}

/** With 4 events the search runs in a few seconds. With 5 it takes ten times as long. */
const LENGTH = 4;

test("SCAN-053 SCAN-055 SCAN-056 no order of events turns a photo twice, loses one, or changes the pages after they are complete", async () => {
  let sequences: readonly (readonly Event[])[] = [[]];
  const wrong: string[] = [];
  for (let length = 1; length <= LENGTH; length += 1) {
    const results = await longer(sequences);
    wrong.push(...results.flatMap(({ events, problems }) => problems.map((problem) => `${events.join(", ")}: ${problem}`)));
    // A sequence that went wrong goes on wrong.
    sequences = results.filter(({ problems }) => problems.length === 0).map(({ events }) => events);
  }

  expect(wrong).toEqual([]);
}, 60_000);

test.each<readonly Event[]>([
  ["region held", "sideways", "cut fails", "hand in", "reload"],
  ["region held", "sideways", "hand in", "cut fails", "reload"],
  ["region held", "hand in", "cut fails", "sideways", "reload"],
  ["different", "region", "refused", "region", "sideways"],
  ["different", "region", "refused", "remove the failed", "region", "sideways"],
])("SCAN-053 SCAN-055 SCAN-056 a longer order: %s, %s, %s, %s, %s", async (...events) => {
  expect((await ran(events))?.problems).toEqual([]);
});

test.each<readonly Event[]>([
  ["region held", "sideways", "cut fails", "region of the failed", "upright", "upright"],
  ["region held", "sideways", "cut fails", "region of the failed", "last upright", "upright"],
  ["region held", "sideways", "cut fails", "upright", "region of the failed", "upright"],
  ["region held", "sideways", "cut", "refused", "region of the failed", "last upright", "upright"],
])("SCAN-053 a second region takes the place of the turned photo too: %s, %s, %s, %s, %s", async (...events) => {
  expect(await ran(events)).toMatchObject({ problems: [], shown: 1 });
});

test.each<{ readonly events: readonly Event[] }>([
  { events: ["region held", "sideways", "cut fails", "region of the failed", "remove one of several", "sideways"] },
  { events: ["region held", "sideways", "cut fails", "region of the failed", "remove one of several", "refused"] },
  { events: ["upright", "region", "refused", "region", "region of the failed", "remove one of several", "refused"] },
])("SCAN-053 a photo stays while another one is still to replace it: $events", async ({ events }) => {
  expect(await ran(events)).toMatchObject({ problems: [] });
});

test.each<{ readonly events: readonly Event[] }>([
  { events: ["upright", "region", "region held", "cut fails", "region of the failed", "upright", "upright"] },
  { events: ["upright", "region", "region held", "cut fails", "region of the failed", "last upright", "upright"] },
  { events: ["upright", "region", "region held", "cut fails", "upright", "region of the failed", "upright"] },
  { events: ["upright", "region", "region held", "cut fails", "region of the failed", "last refused", "upright"] },
  { events: ["region", "region held", "cut fails", "region of the failed", "reload", "upright"] },
])("SCAN-052 a part takes the place of the region that it was made from: $events", async ({ events }) => {
  expect(await ran(events)).toMatchObject({ problems: [], good: 1 });
});

test("SCAN-055 after Done a photo is still turned once the region in its place is refused", async () => {
  expect(await ran(["region held", "sideways", "cut", "hand in", "refused"])).toMatchObject({ problems: [], sent: 3 });
});
