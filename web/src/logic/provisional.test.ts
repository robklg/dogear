// Which photos can still get a mark, without rendering.
import { describe, expect, test } from "vitest";

import { canStillBeMarked, type OrderedPage, type OrderedPhoto } from "./provisional";

function page(number: number | null, words = 100, isGiven = true): OrderedPage {
  return { number, words, isGiven };
}

function photo(id: string, pages: readonly OrderedPage[], changes: Partial<OrderedPhoto> = {}): OrderedPhoto {
  return { id, pages, retakeOf: null, isRegion: false, isUsed: true, isKnown: true, ...changes };
}

/** A photo that is taken and has no answer. */
const next = (changes: Partial<OrderedPhoto> = {}): OrderedPhoto =>
  photo("next", [], { isKnown: false, ...changes });

const ends = (...photos: readonly OrderedPhoto[]): readonly string[] => [...canStillBeMarked(photos)].sort();

describe("the photos at the ends", () => {
  test("SCAN-066 while a photo is not known, the photos with the first and the last page are provisional", () => {
    const photos = [photo("a", [page(10)]), photo("b", [page(11)]), photo("c", [page(12)])];

    expect(ends(...photos, next())).toEqual(["a", "c"]);
    expect(ends(photo("a", [page(10)]), next())).toEqual(["a"]);
  });

  test("SCAN-066 a photo of two pages that gives the last page is provisional", () => {
    expect(ends(photo("a", [page(10)]), photo("b", [page(11), page(12)]), next())).toEqual(["a", "b"]);
    expect(ends(photo("a", [page(10)]), photo("b", [page(11), page(12)]), photo("c", [page(9)]), next())).toEqual([
      "b",
      "c",
    ]);
  });

  test("SCAN-066 a page without words is no end", () => {
    const after = [photo("text", [page(12, 40)]), photo("picture", [page(13, 0)])];
    const before = [photo("picture", [page(11, 0)]), photo("text", [page(12)]), photo("last", [page(13)])];
    const two = [photo("text", [page(12)]), photo("one", [page(13, 0)]), photo("other", [page(14, 0)])];

    expect(ends(...after, next())).toEqual(["text"]);
    expect(ends(...before, next())).toEqual(["last", "text"]);
    expect(ends(...two, next())).toEqual(["text"]);
  });

  test("SCAN-066 a photo of a page with text beside a page without words at an end is provisional", () => {
    const photos = [photo("a", [page(10)]), photo("b", [page(11)]), photo("c", [page(12), page(13, 0)])];

    expect(ends(...photos, next())).toEqual(["a", "c"]);
  });

  test("SCAN-066 a photo with no words at all is never provisional", () => {
    expect(ends(photo("a", [page(10)]), photo("b", [page(11, 0)]), next())).toEqual(["a"]);
    expect(ends(photo("a", [page(10, 0)]), photo("b", [page(11, 0)]), next())).toEqual([]);
  });

  test("SCAN-066 a photo without a told number is provisional as the first and as the last one taken", () => {
    const unnumbered = photo("u", [page(null)]);

    expect(ends(unnumbered, photo("a", [page(10)]), photo("b", [page(11)]), next())).toEqual(["b", "u"]);
    expect(ends(photo("a", [page(10)]), photo("b", [page(11)]), unnumbered, next())).toEqual(["a", "u"]);
    expect(ends(photo("a", [page(10)]), unnumbered, photo("b", [page(11)]), next())).toEqual(["a", "b"]);
  });

  test("SCAN-066 pages that are photographed out of order", () => {
    const photos = [photo("twenty", [page(20)]), photo("unnumbered", [page(null)]), photo("twelve", [page(12)])];

    expect(ends(...photos, next())).toEqual(["twelve", "unnumbered"]);
  });

  test("SCAN-066 a page without a number goes first with the numbered page beside it on its photo", () => {
    const photos = [photo("twenty", [page(20)]), photo("spread", [page(null), page(12)])];

    expect(ends(...photos, next())).toEqual(["spread", "twenty"]);
  });

  test("SCAN-066 a photo that is not used, and a page that another photo gives, are no end", () => {
    const first = photo("a", [page(10)]);
    const second = photo("b", [page(11)]);

    expect(ends(first, second, photo("unused", [page(12)], { isUsed: false }), next())).toEqual(["a", "b"]);
    expect(ends(first, second, photo("elsewhere", [page(12, 100, false)]), next())).toEqual(["a", "b"]);
  });

  test("SCAN-066 the pages of a photo whose marks are not known are no end", () => {
    expect(ends(photo("a", [page(12)]), photo("b", [page(13)], { isKnown: false }))).toEqual(["a"]);
  });
});

describe("a region and a retake", () => {
  test("SCAN-066 a region at an end is not provisional, nor is the photo beside it", () => {
    const region = photo("region", [page(12)], { isRegion: true });
    const photos = [photo("a", [page(10)]), photo("b", [page(11)]), region];

    expect(ends(...photos, next())).toEqual(["a"]);
    expect(ends(...photos, next({ retakeOf: "region" }))).toEqual(["a", "region"]);
  });

  test("SCAN-066 a photo whose retake is awaited is provisional wherever it stands", () => {
    const photos = [photo("a", [page(10)]), photo("b", [page(11)]), photo("c", [page(12)])];

    expect(ends(...photos, next({ retakeOf: "b" }))).toEqual(["a", "b", "c"]);
  });

  test("SCAN-066 with every photo known, none is provisional", () => {
    expect(ends(photo("a", [page(10)]), photo("b", [page(11)], { retakeOf: "a" }))).toEqual([]);
  });
});
