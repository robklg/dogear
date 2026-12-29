// The camera for pages while reading, on the app of the fakes.
import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { bookworm, device, fox, type Device, type OpenApp } from "../test/app";
import { settled } from "../test/fakes";
import { keptDevice, madeScanning, refused } from "../test/scanning";
import type { RejectionCode } from "./ports";
import type { DeviceReadingSession } from "./device-record";
import { createReadingCamera } from "./reading-camera";

const minutes = 60_000;
const PHOTO = new Blob(["page"], { type: "image/jpeg" });

type Reader = Device & OpenApp;

/** A device on which bookworm has read for ten minutes. */
async function reading(): Promise<Reader> {
  const made = device();
  made.server.holdSignIn(bookworm);
  const app = await made.open();
  await settled();
  app.logic.reading.start(fox.id);
  await settled();
  made.clock.advance(10 * minutes);
  app.logic.reading.tick();
  return { ...made, ...app };
}

async function reload(reader: Reader): Promise<Reader> {
  reader.close();
  const app = await reader.open();
  await settled();
  return { ...reader, ...app };
}

const session = ({ logic }: Reader): DeviceReadingSession => logic.reading.session.value;
const camera = ({ logic }: Reader) => logic.readingCamera;
const elapsed = ({ logic }: Reader): number => logic.reading.elapsedMilliseconds.value;
const written = ({ server }: Reader): string[] => server.received.map(({ kind }) => kind);
const request = (reader: Reader) => camera(reader).request.value?.sentence ?? null;

async function open(reader: Reader): Promise<void> {
  camera(reader).open();
  await settled();
}

async function close(reader: Reader): Promise<void> {
  camera(reader).close();
  await settled();
}

async function take(reader: Reader): Promise<void> {
  camera(reader).shutter()(PHOTO);
  await settled();
}

/** Take a photo that the core server refuses, or names to be taken again. */
async function takeBad(reader: Reader, how: RejectionCode | "marked"): Promise<void> {
  if (how === "marked") {
    reader.server.cutOffNextScan();
  } else {
    reader.server.rejectNextScan(how);
  }
  await take(reader);
}

/** Close the camera and open it again, as a reader does later. */
async function openAgain(reader: Reader): Promise<void> {
  await close(reader);
  await open(reader);
}

describe("the pause of the camera", () => {
  test("SCAN-058 opening while the timer runs pauses it at that moment, and the close starts it at its own", async () => {
    const reader = await reading();

    await open(reader);
    expect(session(reader).kind).toBe("paused");
    expect(camera(reader).isOpen.value).toBe(true);
    reader.clock.advance(3 * minutes);
    await close(reader);

    expect(session(reader).kind).toBe("reading");
    expect(camera(reader).isOpen.value).toBe(false);
    reader.clock.advance(2 * minutes);
    reader.logic.reading.tick();
    expect(elapsed(reader)).toBe(12 * minutes);
    // Those of "Pause" and "Read on" by hand.
    expect(written(reader)).toEqual(["start", "stop", "timer"]);
  });

  test("SCAN-058 after a pause by hand the close leaves the timer paused", async () => {
    const reader = await reading();
    reader.logic.reading.pause();
    await settled();

    await open(reader);
    expect(camera(reader).closeLabel.value).toBe("closePhoto");
    await close(reader);

    expect(session(reader).kind).toBe("paused");
    expect(written(reader)).toEqual(["start", "stop"]);
  });

  test("SCAN-058 after a running timer the way back says to read on", async () => {
    const reader = await reading();

    await open(reader);

    expect(camera(reader).closeLabel.value).toBe("readOnAction");
  });

  test("SCAN-058 with 999 reading intervals the camera opens, and the timer runs again", async () => {
    const reader = await reading();
    for (let interval = 1; interval < 999; interval += 1) {
      reader.logic.reading.pause();
      reader.clock.advance(1000);
      reader.logic.reading.readOn();
    }
    await settled();

    await open(reader);
    await close(reader);

    expect(session(reader).kind).toBe("reading");
  });

  test("SCAN-058 with 1000 reading intervals a running timer offers no camera and opens none", async () => {
    const reader = await reading();
    for (let interval = 1; interval < 1000; interval += 1) {
      reader.logic.reading.pause();
      reader.clock.advance(1000);
      reader.logic.reading.readOn();
    }
    await settled();

    expect(camera(reader).offered.value).toBe(false);
    await open(reader);

    expect(camera(reader).isOpen.value).toBe(false);
    expect(session(reader).kind).toBe("reading");
  });

  test.each<[string, (other: Reader) => void]>([
    ["reads on", (other) => { other.logic.reading.readOn(); }],
    ["stops", (other) => { other.logic.reading.stop(); }],
    ["discards", (other) => { other.logic.reading.discard(sessionId(other)); }],
  ])("SCAN-058 another tab that %s closes the camera, and nothing is added later", async (_what, act) => {
    const reader = await reading();
    await open(reader);
    const other: Reader = { ...reader, ...(await reader.open()) };
    await settled();

    act(other);
    await settled();
    reader.logic.reading.reload();
    await settled();

    expect(camera(reader).isOpen.value).toBe(false);
    const before = written(reader);
    await close(reader);
    expect(written(reader)).toEqual(before);
    if (session(reader).kind === "reading") {
      reader.logic.reading.pause();
      await settled();
      expect(camera(reader).isOpen.value).toBe(false);
    }
  });

  test("SCAN-058 a reload with the camera open shows a paused timer and no camera", async () => {
    const reader = await reading();
    await open(reader);

    const after = await reload(reader);

    expect(session(after).kind).toBe("paused");
    expect(camera(after).isOpen.value).toBe(false);
  });

  test("SCAN-058 a reading session that is gone on with another day stays paused until it reads on", async () => {
    const reader = await reading();
    reader.logic.reading.pause();
    reader.logic.view.finishLater();
    await settled();
    reader.clock.advance(24 * 60 * minutes);
    reader.logic.unfinished.open();
    await settled();
    reader.logic.unfinished.goOn(reader.logic.unfinished.sessions.value[0]?.id ?? "");
    await settled();

    await open(reader);
    await close(reader);
    expect(session(reader).kind).toBe("paused");

    reader.logic.reading.readOn();
    await settled();
    await open(reader);
    await close(reader);

    expect(session(reader).kind).toBe("reading");
    reader.logic.reading.stop();
    await settled();
    expect(elapsed(reader)).toBe(10 * minutes);
    const days = reader.server.received.flatMap(({ kind, content }) => (kind === "timer" ? [JSON.stringify(content)] : []));
    expect(days.at(-1)).toContain("2026-03-14");
    expect(days.at(-1)).toContain("2026-03-15");
  });
});

function sessionId(reader: Reader): string {
  const shown = session(reader);
  return shown.kind === "none" ? "" : shown.id;
}

describe("the photos while reading", () => {
  test("SCAN-057 a photo of the first pause is sent once the core server has the stop, also after the close", async () => {
    const reader = await reading();
    reader.server.pause();

    camera(reader).open();
    camera(reader).shutter()(PHOTO);
    await settled();
    camera(reader).close();
    await settled();
    expect(reader.server.scans).toHaveLength(0);

    reader.server.resume();
    await settled();

    expect(reader.server.scans).toHaveLength(1);
  });

  test("SCAN-057 a photo of an outage waits and is sent later", async () => {
    const reader = await reading();
    reader.server.goDown();
    await open(reader);
    await take(reader);
    await close(reader);
    expect(reader.server.scans).toHaveLength(0);

    reader.server.comeUp();
    await reader.logic.wake();
    await settled();

    expect(reader.server.scans).not.toHaveLength(0);
  });

  test("SCAN-057 several photos of one opening keep their order, and each shows at once", async () => {
    const reader = await reading();
    await open(reader);
    reader.server.pause();

    await take(reader);
    await take(reader);
    await take(reader);

    expect(camera(reader).taken.value).toHaveLength(3);
    expect(camera(reader).taken.value.every(({ image }) => image !== null)).toBe(true);
    expect(camera(reader).taken.value.map(({ id }) => id)).toEqual(
      reader.logic.scanning.photos.value.map(({ thumbnailId }) => thumbnailId),
    );
  });

  test.each<[string, boolean, (reader: Reader) => void]>([
    ["read", false, () => undefined],
    ["marked", false, (reader) => { reader.server.cutOffNextScan(); }],
    ["to be turned", false, (reader) => { reader.server.nextScanReads([{ number: 3, words: 11, orientation: "left" }]); }],
    ["refused", false, (reader) => { reader.server.rejectNextScan("page_not_recognised"); }],
    ["one too many", false, (reader) => { reader.server.rejectNextScan("scans_too_many"); }],
    ["waiting", true, (reader) => { reader.server.goDown(); }],
  ])("SCAN-059 of a photo that is %s only that it was taken and whether its answer is awaited shows", async (_how, isAwaited, prepare) => {
    const reader = await reading();
    await open(reader);
    prepare(reader);

    await take(reader);

    expect(camera(reader).taken.value.map((photo) => Object.keys(photo))).toEqual([["id", "image", "isAwaited"]]);
    expect(camera(reader).taken.value.map((photo) => photo.isAwaited)).toEqual([isAwaited]);
    expect(camera(reader).request.value).toBeNull();
  });

  test("SCAN-059 the answer of a photo is awaited while it is sent, and no longer before its marks are there", async () => {
    const reader = await reading();
    await open(reader);
    reader.server.pause();
    await take(reader);
    expect(camera(reader).taken.value.map((photo) => photo.isAwaited)).toEqual([true]);
    reader.server.getReadingSession = async () => new Promise(() => undefined);

    reader.server.resume();
    await settled();

    expect(camera(reader).taken.value.map((photo) => photo.isAwaited)).toEqual([false]);
  });

  test("SCAN-059 SCREEN-025 a photo that waits is told on the summary screen and not on the reading screen", async () => {
    const reader = await reading();
    await open(reader);
    reader.server.rejectNextScan("page_reading_unavailable");
    await take(reader);
    await close(reader);

    expect(reader.logic.view.screen.value).toBe("reading");
    expect(reader.logic.view.unreadNotice.value).toBeNull();
    expect(reader.logic.view.offersSendNow.value).toBe(false);

    reader.logic.reading.stop();
    reader.logic.reading.markScanned(true);
    await settled();

    expect(reader.logic.view.screen.value).not.toBe("reading");
    expect(reader.logic.view.unreadNotice.value).toBe("pagesUnreadNotice");
    expect(reader.logic.view.offersSendNow.value).toBe(true);
  });

  test("SCREEN-003 SCREEN-025 a write that waits still offers to send now on the reading screen", async () => {
    const reader = await reading();
    reader.server.goDown();
    reader.logic.reading.pause();
    await settled();

    expect(reader.logic.view.screen.value).toBe("reading");
    expect(reader.logic.view.offersSendNow.value).toBe(true);
  });
});

describe("the retake request", () => {
  test("SCAN-060 a marked photo is asked for at the next opening, not in the one in which it was taken", async () => {
    const reader = await reading();
    await open(reader);
    await takeBad(reader, "marked");
    expect(request(reader)).toBeNull();

    await openAgain(reader);

    expect(request(reader)).toEqual({ message: "retakeOnePage", values: { numbers: "12" } });
  });

  test("SCAN-060 an answer about an earlier photo that comes while the camera is open is asked for in it", async () => {
    const reader = await reading();
    await open(reader);
    reader.server.pause();
    reader.server.cutOffNextScan();
    await take(reader);
    await openAgain(reader);
    expect(request(reader)).toBeNull();

    reader.server.resume();
    await settled();

    expect(request(reader)).not.toBeNull();
  });

  test.each(["marked", "page_not_recognised"] as const)(
    "SCAN-060 DEVICE-026 a %s photo is asked for once, also after a reload",
    async (how) => {
      const reader = await reading();
      await open(reader);
      await takeBad(reader, how);
      await openAgain(reader);
      expect(request(reader)).not.toBeNull();

      const after = await reload(reader);
      await open(after);
      expect(request(after)).toBeNull();
      await openAgain(after);

      expect(request(after)).toBeNull();
      expect(after.logic.scanning.photos.value.map(({ needsRetake }) => needsRetake)).toEqual([true]);
    },
  );

  test("SCAN-060 two marked photos are asked for one after the other when the first is taken again", async () => {
    const reader = await reading();
    await open(reader);
    reader.server.nextScanShows(3);
    await take(reader);
    reader.server.cutOffNextScan();
    await take(reader);
    reader.server.cutOffNextScan();
    await take(reader);
    await openAgain(reader);
    const first = camera(reader).request.value?.image;

    camera(reader).takeAgain();
    await take(reader);

    expect(camera(reader).request.value).not.toBeNull();
    expect(camera(reader).request.value?.image).not.toBe(first);
    expect(camera(reader).request.value?.isChosen).toBe(false);
  });

  test("SCAN-060 a reader who takes none sees the first in this opening and the second in the next", async () => {
    const reader = await reading();
    await open(reader);
    await takeBad(reader, "marked");
    await takeBad(reader, "page_not_recognised");
    await openAgain(reader);
    const first = request(reader);
    await take(reader);
    expect(request(reader)).toEqual(first);

    await openAgain(reader);

    expect(request(reader)).toEqual({ message: "rejectionPageNotRecognised", values: {} });
  });

  test("SCAN-060 only the button of the request makes the next photo a retake", async () => {
    const reader = await reading();
    await open(reader);
    await takeBad(reader, "marked");
    await openAgain(reader);
    const first = reader.server.scans[0]?.scanId;

    await take(reader);
    camera(reader).takeAgain();
    expect(camera(reader).request.value?.isChosen).toBe(true);
    camera(reader).cancelRetake();
    expect(camera(reader).request.value?.isChosen).toBe(false);
    await take(reader);
    camera(reader).takeAgain();
    await take(reader);

    expect(reader.server.scans.map(({ retakeOf }) => retakeOf)).toEqual([undefined, undefined, undefined, first]);
    expect(camera(reader).request.value).toBeNull();
  });

  const BAD = ["marked", "page_not_recognised", "page_photo_malformed"] as const;
  test.each(BAD.flatMap((first) => BAD.map((second) => [first, second] as const)))(
    "SCAN-060 DEVICE-026 the photo in place of a %s one that is %s is not asked for",
    async (first, second) => {
      const reader = await reading();
      await open(reader);
      await takeBad(reader, first);
      await openAgain(reader);
      camera(reader).takeAgain();
      await takeBad(reader, second);

      await openAgain(reader);
      expect(request(reader)).toBeNull();
      await openAgain(reader);
      expect(request(reader)).toBeNull();

      const after = await reload(reader);
      await open(after);
      expect(request(after)).toBeNull();
      const again = await reload(after);
      await open(again);

      expect(request(again)).toBeNull();
    },
  );

  test("SCAN-060 a photo that was taken again on the scan screen and is marked is not asked for", async () => {
    const reader = await reading();
    reader.logic.reading.stop();
    await settled();
    reader.server.cutOffNextScan();
    reader.logic.scanning.add(PHOTO);
    await settled();
    reader.logic.scanning.retake(reader.logic.scanning.photos.value[0]?.id ?? "");
    reader.server.cutOffNextScan();
    reader.logic.scanning.add(PHOTO);
    await settled();
    reader.logic.reading.readOn();
    await settled();

    await open(reader);

    expect(request(reader)).toBeNull();
  });

  test("SCAN-060 the retake of a photo without a page removes it from the device and sends no removal", async () => {
    const reader = await reading();
    let removals = 0;
    const remove = reader.server.removeScan;
    reader.server.removeScan = async (...args) => {
      removals += 1;
      return remove(...args);
    };
    await open(reader);
    await takeBad(reader, "page_not_recognised");
    await openAgain(reader);
    const first = camera(reader).taken.value[0]?.id;
    camera(reader).takeAgain();

    camera(reader).shutter()(null);
    await settled();
    expect(camera(reader).taken.value.map(({ id }) => id)).toEqual([first]);
    expect(camera(reader).request.value?.isChosen).toBe(true);

    await take(reader);

    expect(camera(reader).taken.value.map(({ id }) => id)).not.toContain(first);
    expect(camera(reader).taken.value).toHaveLength(1);
    expect(removals).toBe(0);
  });

  test("SCAN-060 a photo that is one too many is not asked for", async () => {
    const reader = await reading();
    await open(reader);
    await takeBad(reader, "scans_too_many");

    await openAgain(reader);

    expect(request(reader)).toBeNull();
  });

  test.each<[string, number[], Record<string, string>, string]>([
    ["one told number", [12], { numbers: "12" }, "retakeOnePage"],
    ["two told numbers", [12, 13], { numbers: "12, 13" }, "retakeSomePages"],
    ["no told number", [], {}, "retakeThis"],
  ])("SCAN-060 the sentence names %s", async (_name, numbers, values, message) => {
    const reader = await reading();
    const recorded = reader.server.getReadingSession;
    reader.server.getReadingSession = async (id) => {
      const answer = await recorded(id);
      const scan = reader.server.scans[0];
      if (answer.kind !== "confirmed" || scan === undefined) {
        return answer;
      }
      const pages = numbers.length === 0 ? [{ given: true, reason: "cut_off" as const }] : numbers.map((number) => ({ number, given: true, reason: "cut_off" as const }));
      return {
        ...answer,
        data: {
          ...answer.data,
          photosToRetake: [{ scanId: scan.scanId, reason: "cut_off" as const }],
          photoPages: [{ scanId: scan.scanId, pages }],
        },
      };
    };
    reader.server.nextScanReads(numbers.length === 0 ? [{ words: 11 }] : numbers.map((number) => ({ number, words: 11 })));
    await open(reader);
    await take(reader);

    await openAgain(reader);

    expect(request(reader)).toEqual({ message, values });
  });

  test("SCAN-060 a camera that opens before the stored photos are read asks for an earlier one", async () => {
    const stored = keptDevice();
    const before = madeScanning(stored);
    await settled();
    before.answers.push(refused("page_not_recognised"));
    before.scanning.add(PHOTO);
    await settled();

    const page = madeScanning(stored);
    page.session.value = {
      kind: "paused",
      id: "session-1",
      bookId: "book-1",
      startedAt: "2026-03-14T16:00:00.000Z",
      stoppedAt: "2026-03-14T16:10:00.000Z",
    };
    const opened = createReadingCamera({
      scanning: page.scanning,
      reading: {
        session: page.session,
        canPause: signal(false),
        pause: () => undefined,
        readOn: () => undefined,
      },
    });
    opened.open();
    expect(opened.taken.value).toEqual([]);
    await settled();

    expect(opened.request.value?.sentence).toEqual({ message: "rejectionPageNotRecognised", values: {} });
  });

  test("SCAN-060 no request and no camera without a paused reading session", async () => {
    const reader = await reading();
    await open(reader);
    await takeBad(reader, "marked");
    await openAgain(reader);

    reader.logic.reading.stop();
    await settled();

    expect(camera(reader).isOpen.value).toBe(false);
    expect(camera(reader).request.value).toBeNull();
  });
});
