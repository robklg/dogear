import { signal } from "@preact/signals";
import { describe, expect, test } from "vitest";

import { settled } from "../test/fakes";
import {
  idAt,
  keptDevice,
  madeScanning,
  PHOTO,
  read,
  refused,
  UNREACHABLE,
  type MadeScanning,
  type ScanAnswer,
} from "../test/scanning";
import type { PlainSentence } from "../messages";
import { createPageNote, likelyNext } from "./next-page";

const START: PlainSentence = { message: "scanStart", values: { page: "41" } };
const next = (page: number): PlainSentence => ({ message: "nextPageNote", values: { page: String(page) } });

test.each<[string, number | null, number | null, number | null]>([
  ["without a last page", null, 48, null],
  ["after the last page of the book", 48, 48, null],
  ["one page before it", 47, 48, 48],
  ["with a last page beyond the count, of another printing", 50, 48, 51],
  ["of a book without a page count", 12, null, 13],
])("SCAN-061 the likely next page %s", (_name, last, count, expected) => {
  expect(likelyNext(last, count)).toBe(expected);
});

/** The line of the camera on the photos of a page, for a book of 48 pages with a bookmark at page 41. */
function noteOf(page: MadeScanning) {
  return createPageNote({ scanning: page.scanning, startNote: signal(START), pageCount: signal(48) });
}

async function opened(device = keptDevice()): Promise<MadeScanning> {
  const page = madeScanning(device);
  await settled();
  return page;
}

async function take(page: MadeScanning, answer: ScanAnswer): Promise<void> {
  page.answers.push(answer);
  page.scanning.add(PHOTO);
  await settled();
}

describe("the line of the likely next page", () => {
  test("SCAN-044 SCAN-061 goes from the start page to the next page after each photo", async () => {
    const page = await opened();
    const note = noteOf(page);
    expect(note.value).toEqual(START);

    await take(page, read({ number: 57, words: 200 }));
    expect(note.value).toEqual(next(58));

    await take(page, read({ number: 58, words: 200 }, { number: 59, words: 200 }));
    expect(note.value).toEqual(next(60));
  });

  test("SCAN-061 names the page after the highest one, whatever was photographed last", async () => {
    const page = await opened();
    const note = noteOf(page);
    await take(page, read({ number: 30, words: 200 }));
    await take(page, read({ number: 28, words: 200 }));
    expect(note.value).toEqual(next(31));

    page.answers.push(read({ number: 28, words: 200 }));
    page.scanning.retake(idAt(page, 1));
    page.scanning.add(PHOTO);
    await settled();

    expect(note.value).toEqual(next(31));
  });

  test.each<[string, ScanAnswer[]]>([
    ["while the first photo is on its way", [UNREACHABLE]],
    ["while a second one waits during an outage", [read({ number: 57, words: 200 }), UNREACHABLE]],
    ["after a photo that was refused", [refused("page_not_recognised")]],
    ["after a photo without a number", [read({ words: 200 })]],
    ["after the last page of the book", [read({ number: 48, words: 200 })]],
  ])("SCAN-044 is never the start page once there is a photo: none %s", async (_name, answers) => {
    const page = await opened();
    const note = noteOf(page);
    for (const answer of answers) {
      await take(page, answer);
    }
    expect(note.value).toBeNull();
  });

  test("SCAN-044 is not the start page before the stored photos are read, and not after that", async () => {
    const device = keptDevice();
    await take(await opened(device), UNREACHABLE);

    const after = madeScanning(device);
    after.answers.push(UNREACHABLE);
    const note = noteOf(after);
    expect(note.value).toBeNull();
    await settled();

    expect(note.value).toBeNull();
  });

  test("SCAN-044 is not the start page while the first count of the core server is awaited", async () => {
    const page = await opened();
    const note = noteOf(page);

    page.scanning.recount();

    expect(note.value).toBeNull();
  });

  test("SCAN-044 is not the start page where the core server counts pages, and is it once the only photo is removed", async () => {
    const elsewhere = await opened();
    const note = noteOf(elsewhere);
    elsewhere.scanning.recount();
    await settled();
    // The stand-in counts one page of another device.
    expect(note.value).toBeNull();

    const page = await opened();
    const own = noteOf(page);
    // A refused one: the stand-in counts a page of each reading session that it is asked about.
    await take(page, refused("page_not_recognised"));
    page.scanning.remove(idAt(page));
    await settled();

    expect(own.value).toEqual(START);
  });

  test("SCAN-061 counts no number that the core server does not tell, and the pages of another device", async () => {
    const page = await opened();
    const note = noteOf(page);
    await take(page, read({ number: 40, words: 200 }));
    page.named.current = {
      toRetake: [],
      pages: [
        { scanId: idAt(page), pages: [{ given: true }] },
        { scanId: "another-device", pages: [{ number: 20, given: true }] },
      ],
    };
    page.scanning.recount();
    await settled();

    expect(note.value).toEqual(next(21));
  });
});
