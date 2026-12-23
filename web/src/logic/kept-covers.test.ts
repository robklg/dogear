import { expect, test } from "vitest";

import { fakeCoverStore, settled, type FakeCoverStore } from "../test/fakes";
import { createKeptCovers, type KeptCovers } from "./kept-covers";
import type { Answer } from "./ports";

const cover: Answer<Blob> = { kind: "confirmed", data: new Blob(["a cover"]) };
const unreachable: Answer<Blob> = { kind: "unreachable" };

interface Device {
  readonly store: FakeCoverStore;
  readonly covers: KeptCovers;
  /** The books whose cover was asked for, in order. */
  readonly asked: string[];
}

function device(answer: (bookId: string) => Answer<Blob> | Promise<Answer<Blob>> = () => cover): Device {
  const store = fakeCoverStore();
  const asked: string[] = [];
  const covers = createKeptCovers({
    store,
    api: {
      getBookCover: async (bookId) => {
        asked.push(bookId);
        return Promise.resolve(answer(bookId));
      },
    },
  });
  return { store, covers, asked };
}

test("DEVICE-010 each cover is fetched once and kept", async () => {
  const { store, covers, asked } = device();

  await covers.keep(["fox", "owl"]);
  await covers.keep(["fox", "owl", "hare"]);

  expect(asked).toEqual(["fox", "owl", "hare"]);
  expect([...store.covers.keys()]).toEqual(["fox", "owl", "hare"]);
});

test("DEVICE-010 the covers of an earlier visit are known without a request, and each round tells what is held", async () => {
  const store = fakeCoverStore();
  await store.put("fox", new Blob(["a cover"]));
  const covers = createKeptCovers({ store, api: { getBookCover: async () => Promise.resolve(cover) } });
  await settled();
  expect([...covers.held.value]).toEqual(["fox"]);

  await covers.keep(["owl"]);

  expect([...covers.held.value]).toEqual(["owl"]);
});

test("DEVICE-010 the cover of a book that is gone is removed", async () => {
  const { store, covers } = device();
  await covers.keep(["fox", "owl"]);

  await covers.keep(["owl"]);

  expect([...store.covers.keys()]).toEqual(["owl"]);
});

test("DEVICE-010 a cover without an answer is fetched the next time, and ends the round", async () => {
  let down = true;
  const { store, covers, asked } = device(() => (down ? unreachable : cover));
  await covers.keep(["fox", "owl"]);
  expect(asked).toEqual(["fox"]);

  down = false;
  await covers.keep(["fox", "owl"]);

  expect([...store.covers.keys()]).toEqual(["fox", "owl"]);
});

test("DEVICE-010 a cover that the core server refuses holds back no other", async () => {
  const { store, covers } = device((bookId) => (bookId === "fox" ? { kind: "rejected", code: "book_cover_unknown" } : cover));

  await covers.keep(["fox", "owl"]);

  expect([...store.covers.keys()]).toEqual(["owl"]);
});

test("DEVICE-010 a cover that arrives after the sign-out is not kept", async () => {
  let arrive: (answer: Answer<Blob>) => void = () => undefined;
  const { store, covers, asked } = device(
    async () =>
      new Promise((resolve) => {
        arrive = resolve;
      }),
  );
  const keeping = covers.keep(["fox", "owl"]);
  await settled();
  expect(asked).toEqual(["fox"]);

  const forgetting = covers.keep([]);
  arrive(cover);
  await Promise.all([keeping, forgetting]);

  expect(store.covers.size).toBe(0);
  expect(asked).toEqual(["fox"]);
});

test("DEVICE-010 a browser without a store of covers asks for none", async () => {
  const { store, covers, asked } = device();
  store.switchOff();

  await covers.keep(["fox"]);

  expect(asked).toEqual([]);
});
