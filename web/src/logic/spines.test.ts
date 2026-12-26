import { signal } from "@preact/signals";
import { expect, test } from "vitest";

import { knownLanguage } from "../mock/language";
import { fakeBookId, fakeCoverPixels, settled } from "../test/fakes";
import type { Book } from "./ports";
import { colourOfTitle, lookOf, thicknessOf } from "./spine";
import { createSpines } from "./spines";

const plain: Book = { id: fakeBookId(1), title: "The Fox and the Crow", language: knownLanguage("en"), hasCover: false };
const covered: Book = { ...plain, id: fakeBookId(2), title: "The Tortoise and the Hare", pageCount: 325, hasCover: true };
const red = Uint8ClampedArray.from([200, 20, 20, 255]);
const address = (id: string): string => `/covers/${id}`;

function device(books: readonly Book[], withAddress = true) {
  const list = signal(books);
  const known = signal(withAddress);
  const pixels = fakeCoverPixels();
  const spines = createSpines({
    pixels,
    books: {
      list,
      coverOf: (id) => (known.value && id !== null ? address(id) : null),
    },
  });
  return { list, known, pixels, spines };
}

test("SCREEN-046 a book without a cover takes the colour of its title at once", () => {
  const { spines, pixels } = device([plain]);

  expect(spines.of(plain)).toEqual({ thickness: thicknessOf(undefined), ...lookOf(colourOfTitle(plain.title)) });
  expect(pixels.asked).toEqual([]);
});

test("SCREEN-046 a cover is plain while it is awaited, and then gives its colour", async () => {
  const { spines, pixels } = device([covered]);
  pixels.show(address(covered.id), red);

  expect(spines.of(covered)).toEqual({ thickness: 0.5, background: null, ink: "dark" });
  await settled();

  expect(spines.of(covered)).toEqual({ thickness: 0.5, ...lookOf([200, 20, 20]) });
});

test("SCREEN-046 a picture that does not load leaves the colour of the title", async () => {
  const { spines } = device([covered]);

  await settled();

  expect(spines.of(covered)).toEqual({ thickness: 0.5, ...lookOf(colourOfTitle(covered.title)) });
});

test("SCREEN-046 a picture that did not load is asked for again when the network returns", async () => {
  const other = { ...covered, id: fakeBookId(3) };
  const { spines, pixels } = device([covered, other]);
  pixels.show(address(other.id), red);
  await settled();

  pixels.show(address(covered.id), red);
  spines.wake();
  await settled();

  expect(spines.of(covered).background).toBe(lookOf([200, 20, 20]).background);
  expect(pixels.asked).toEqual([address(covered.id), address(other.id), address(covered.id)]);
});

test("SCREEN-046 each cover is asked for once, one after another", async () => {
  const other = { ...covered, id: fakeBookId(3) };
  const { list, pixels } = device([covered, other]);
  pixels.pause();
  await settled();
  expect(pixels.asked).toEqual([address(covered.id)]);

  pixels.resume();
  await settled();
  list.value = [other, covered, plain];
  await settled();

  expect(pixels.asked).toEqual([address(covered.id), address(other.id)]);
});

test("SCREEN-046 a cover without an address waits for it", async () => {
  const { spines, known, pixels } = device([covered], false);
  pixels.show(address(covered.id), red);
  await settled();
  expect(spines.of(covered).background).toBeNull();

  known.value = true;
  await settled();

  expect(spines.of(covered).background).toBe(lookOf([200, 20, 20]).background);
});
