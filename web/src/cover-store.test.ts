import { expect, test } from "vitest";

import { browserCoverStore } from "./cover-store";
import { takeFaults } from "./logic";

const addressOf = (bookId: string): string => `/api/books/${bookId}/cover`;
const fox = "00000000-0000-4000-8000-000000000001";
const owl = "00000000-0000-4000-8000-000000000002";

/** The caches of a browser with one cache, which names a request by its whole address. */
function fakeCaches(): { readonly caches: CacheStorage; readonly held: Map<string, Response> } {
  const held = new Map<string, Response>();
  const whole = (address: string): string => new URL(address, "https://dogear.example").href;
  const cache = {
    keys: async () => Promise.resolve([...held.keys()].map((url) => ({ url }))),
    put: async (address: string, response: Response) => {
      held.set(whole(address), response);
      return Promise.resolve();
    },
    delete: async (address: string) => Promise.resolve(held.delete(whole(address))),
  };
  return { caches: { open: async () => Promise.resolve(cache) } as unknown as CacheStorage, held };
}

test("DEVICE-010 a cover is kept under the address that its picture asks for, until it is removed", async () => {
  const { caches, held } = fakeCaches();
  const store = browserCoverStore(() => caches, addressOf);

  await store.put(fox, new Blob(["a cover"]));
  await store.put(owl, new Blob(["another cover"]));
  expect(await store.kept()).toEqual([fox, owl]);
  expect([...held.keys()]).toEqual([fox, owl].map((id) => `https://dogear.example${addressOf(id)}`));

  await store.remove(fox);
  expect(await store.kept()).toEqual([owl]);
});

test("DEVICE-010 a browser without caches keeps no cover", async () => {
  const store = browserCoverStore(() => undefined, addressOf);

  await store.put(fox, new Blob(["a cover"]));
  await store.remove(fox);

  expect(await store.kept()).toBeNull();
});

test("DEVICE-010 a browser that refuses its caches is no fault, for a book then shows its plain cover", async () => {
  const store = browserCoverStore(() => {
    throw new DOMException("The caches are switched off.", "SecurityError");
  }, addressOf);

  await store.put(fox, new Blob(["a cover"]));

  expect(await store.kept()).toBeNull();
  expect(takeFaults()).toEqual([]);
});

test("FAULT-001 a defect in the store of covers is a fault", async () => {
  const store = browserCoverStore(() => {
    throw new TypeError("A defect.");
  }, addressOf);

  expect(await store.kept()).toBeNull();
  expect(takeFaults()).toMatchObject([{ kind: "uncaught", error: "TypeError" }]);
});
