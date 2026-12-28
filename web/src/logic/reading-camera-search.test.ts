// A search over short sequences of events: what a reader does with the camera
// while reading, what the core server answers and a reload, in each order.
import { computed, signal } from "@preact/signals";
import { expect, test } from "vitest";

import { settled } from "../test/fakes";
import {
  keptDevice,
  later,
  madeScanning,
  PHOTO,
  refused,
  SESSION,
  UNREACHABLE,
  UPRIGHT,
  type KeptDevice,
  type MadeScanning,
  type ScanAnswer,
} from "../test/scanning";
import type { DeviceReadingSession } from "./device-record";
import type { PhotoToRetake } from "./ports";
import { createReadingCamera, type ReadingCamera } from "./reading-camera";

/** More answers than a sequence has photos. */
const MOST_SENT = 20;

const STARTED = { id: "session-1", bookId: "book-1", startedAt: "2026-03-14T16:00:00.000Z" };
const RUNNING: DeviceReadingSession = { ...STARTED, kind: "reading" };
const PAUSED: DeviceReadingSession = { ...STARTED, kind: "paused", stoppedAt: "2026-03-14T16:10:00.000Z" };

const EVENTS = [
  "open",
  "close",
  "photo",
  "take again",
  "good",
  "marked",
  "refused",
  "lost",
  "pause or read on",
  "stop",
  "reload",
] as const;
type Event = (typeof EVENTS)[number];

/** One device, the core server that answers when a sequence says so, and what became of both. */
class World {
  private readonly device: KeptDevice = keptDevice();
  private readonly session = signal<DeviceReadingSession>(RUNNING);
  private page: MadeScanning;
  private camera: ReadingCamera;
  private answers: ReturnType<typeof later<ScanAnswer>>[] = [];
  /** The requests that have their answer, by their place among those of the page. */
  private answered = new Set<number>();
  /** The photos that the core server names to take again. */
  private toRetake: readonly PhotoToRetake[] = [];
  /** The photos that the core server read. */
  private readonly read = new Set<string>();
  /** For each photo that was taken in place of another one by the button, the first one of its line. */
  private readonly lineOf = new Map<string, string>();
  /** For each line, the openings in which the camera asked for one of it. */
  private readonly askedIn = new Map<string, Set<number>>();
  private readonly takenHere = new Set<string>();
  private openings = 0;
  private ranBefore = false;
  readonly problems: string[] = [];

  constructor() {
    [this.page, this.camera] = this.loaded();
  }

  private loaded(): [MadeScanning, ReadingCamera] {
    const kept = this.session.peek();
    const page = madeScanning(this.device);
    page.session.value = kept;
    this.answers = Array.from({ length: MOST_SENT }, () => later<ScanAnswer>());
    page.answers.push(...this.answers.map(async ({ answer }) => answer));
    page.named.current = { toRetake: this.toRetake };
    this.answered = new Set();
    const camera = createReadingCamera({
      scanning: page.scanning,
      reading: {
        session: page.session,
        canPause: computed(() => page.session.value.kind === "reading"),
        pause: () => {
          this.show(page, PAUSED);
        },
        readOn: () => {
          this.show(page, RUNNING);
        },
      },
    });
    return [page, camera];
  }

  private show(page: MadeScanning, session: DeviceReadingSession): void {
    this.session.value = session;
    page.session.value = session;
  }

  private pending(): readonly { readonly id: string; readonly retakeOf: string | undefined; readonly place: number }[] {
    return this.page.sent.flatMap(({ id, retakeOf }, place) =>
      this.answered.has(place) || place >= MOST_SENT ? [] : [{ id, retakeOf, place }],
    );
  }

  private answer(how: "good" | "marked" | "refused" | "lost"): boolean {
    const [first] = this.pending();
    if (first === undefined) {
      return false;
    }
    const { id, retakeOf, place } = first;
    this.answered.add(place);
    if (how === "good" || how === "marked") {
      this.read.add(id);
      // A retake that is read answers the mark of the photo that it was taken for.
      this.toRetake = this.toRetake.filter(({ scanId }) => scanId !== retakeOf);
      if (how === "marked") {
        this.toRetake = [...this.toRetake, { scanId: id, reason: "cut_off" }];
      }
      this.page.named.current = { toRetake: this.toRetake };
    }
    const given = how === "lost" ? UNREACHABLE : how === "refused" ? refused("page_not_recognised") : UPRIGHT;
    this.answers[place]?.give(given);
    return true;
  }

  private ids(): readonly string[] {
    return this.page.scanning.photos.value.map((photo) => photo.id);
  }

  private take(isAgain: boolean): boolean {
    if (!this.camera.isOpen.value) {
      return false;
    }
    let line: string | null = null;
    if (isAgain) {
      const request = this.camera.request.value;
      const asked = this.page.scanning.photos.value.find((photo) => photo.image === request?.image);
      if (request === null || asked === undefined) {
        return false;
      }
      line = this.lineOf.get(asked.id) ?? asked.id;
      this.camera.takeAgain();
    }
    const before = new Set(this.ids());
    this.camera.shutter()(PHOTO);
    for (const id of this.ids().filter((each) => !before.has(each))) {
      this.takenHere.add(id);
      if (line !== null) {
        this.lineOf.set(id, line);
      }
    }
    return true;
  }

  private happens(event: Event): boolean {
    const session = this.session.peek();
    switch (event) {
      case "open": {
        if (this.camera.isOpen.value || session.kind === "awaitingSummary") {
          return false;
        }
        this.openings += 1;
        this.takenHere.clear();
        this.ranBefore = session.kind === "reading";
        this.camera.open();
        return true;
      }
      case "close": {
        if (!this.camera.isOpen.value) {
          return false;
        }
        this.camera.close();
        if ((this.session.peek().kind === "reading") !== this.ranBefore) {
          this.problems.push("SCAN-058 the timer does not run after the close as it did before the opening");
        }
        return true;
      }
      case "photo":
        return this.take(false);
      case "take again":
        return this.take(true);
      case "good":
      case "marked":
      case "refused":
      case "lost":
        return this.answer(event);
      case "pause or read on":
        this.show(this.page, session.kind === "reading" ? PAUSED : RUNNING);
        return true;
      case "stop":
        if (session.kind === "awaitingSummary") {
          return false;
        }
        this.show(this.page, SESSION);
        return true;
      case "reload":
        [this.page, this.camera] = this.loaded();
        return true;
    }
  }

  private examine(): void {
    const shown = new Set(this.ids());
    if ([...this.read].some((id) => !shown.has(id))) {
      this.problems.push("SCAN-057 a photo that was read is lost");
    }
    for (const { id, retakeOf } of this.page.sent) {
      if (retakeOf !== undefined && !this.lineOf.has(id)) {
        this.problems.push("SCAN-060 a photo is a retake without the button");
      }
    }
    const request = this.camera.request.value;
    const isPaused = this.session.peek().kind === "paused";
    if (!isPaused && (request !== null || this.camera.isOpen.value)) {
      this.problems.push("SCAN-058 a camera or a request without a paused reading session");
    }
    if (request === null) {
      return;
    }
    const asked = this.page.scanning.photos.value.find((photo) => photo.image === request.image);
    if (asked === undefined) {
      return;
    }
    if (this.takenHere.has(asked.id)) {
      this.problems.push("SCAN-060 a photo is asked for in the opening in which it was taken");
    }
    const line = this.lineOf.get(asked.id) ?? asked.id;
    const openings = new Set([...(this.askedIn.get(line) ?? []), this.openings]);
    this.askedIn.set(line, openings);
    if (openings.size > 1) {
      this.problems.push("SCAN-060 one photo is asked for twice");
    }
  }

  async after(event: Event): Promise<boolean> {
    if (!this.happens(event)) {
      return false;
    }
    await settled();
    this.examine();
    return true;
  }

  get request() {
    return this.camera.request.value;
  }

  /** Every answer comes in the end: nothing waits then. */
  async end(): Promise<void> {
    for (let round = 0; round < MOST_SENT; round += 1) {
      this.page.scanning.wake();
      await settled();
      if (this.pending().length === 0) {
        break;
      }
      while (this.answer("good")) {
        await settled();
      }
    }
    this.examine();
    if (this.page.scanning.waitingSessions.value?.size !== 0) {
      this.problems.push("SCAN-057 a photo waits for good, so the pages are never told to be complete");
    }
  }
}

async function ran(events: readonly Event[]): Promise<World | null> {
  const world = new World();
  await settled();
  for (const event of events) {
    if (!(await world.after(event))) {
      return null;
    }
  }
  return world;
}

async function problemsOf(events: readonly Event[]): Promise<{ events: readonly Event[]; problems: string[] } | null> {
  const world = await ran(events);
  if (world === null) {
    return null;
  }
  await world.end();
  return { events, problems: [...new Set(world.problems)] };
}

const STARTS: readonly (readonly [string, readonly Event[]])[] = [
  ["the timer runs and there is no photo", []],
  ["an earlier photo is marked", ["open", "photo", "marked", "close"]],
  ["an earlier photo is refused", ["open", "photo", "refused", "close"]],
  ["the retake of a refused photo waits", ["open", "photo", "refused", "close", "open", "take again"]],
  ["the retake of a marked photo waits", ["open", "photo", "marked", "close", "open", "take again"]],
];

/** With 4 events the search runs in some seconds. */
const LENGTH = 4;

test.each(STARTS)(
  "SCAN-058 SCAN-060 no order of events loses a page or asks twice, where %s",
  async (_name, start) => {
    expect(await ran(start)).not.toBeNull();
    let sequences: readonly (readonly Event[])[] = [start];
    const wrong: string[] = [];
    for (let length = 1; length <= LENGTH; length += 1) {
      const all = sequences.flatMap((events) => EVENTS.map((event) => [...events, event]));
      const results = (await Promise.all(all.map(problemsOf))).filter((each) => each !== null);
      wrong.push(...results.flatMap(({ events, problems }) => problems.map((each) => `${events.join(", ")}: ${each}`)));
      // A sequence that went wrong goes on wrong.
      sequences = results.filter(({ problems }) => problems.length === 0).map(({ events }) => events);
    }

    expect(wrong.slice(0, 10)).toEqual([]);
  },
  60_000,
);

const AGAIN = ["open", "photo", "refused", "close", "open", "take again"] as const;

test.each<{ readonly events: readonly Event[] }>([
  { events: [...AGAIN, "refused", "close", "open"] },
  { events: [...AGAIN, "marked", "close", "open"] },
  { events: [...AGAIN, "refused", "close", "reload", "open"] },
  { events: [...AGAIN, "marked", "close", "reload", "open"] },
  { events: [...AGAIN, "refused", "close", "open", "close", "open"] },
  { events: [...AGAIN, "marked", "close", "open", "close", "open"] },
])("SCAN-060 DEVICE-026 a longer order asks once in all: $events", async ({ events }) => {
  const world = await ran(events);

  expect(world?.problems).toEqual([]);
  expect(world?.request).toBeNull();
});
