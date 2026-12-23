import { describe, expect, test } from "vitest";

import { takeFaults } from "./logic";
import { browserPhotoStore } from "./photo-store";

const RECORD = { kind: "removal", id: "photo-1", sessionId: "session-1", accountId: "account-1" } as const;

// jsdom has no IndexedDB. A flow test protects the store of a browser: web/flows.
/** A factory whose first connection the browser has closed. `written` holds what a later one took. */
function closingFactory(written: unknown[]): IDBFactory {
  let opened = 0;
  const connection = (closed: boolean) => ({
    transaction: () => {
      if (closed) {
        throw new DOMException("The connection is closing.", "InvalidStateError");
      }
      const transaction: { oncomplete?: () => void; objectStore: () => unknown } = {
        objectStore: () => ({
          put: (record: unknown) => {
            written.push(record);
            queueMicrotask(() => transaction.oncomplete?.());
            return { result: undefined };
          },
        }),
      };
      return transaction;
    },
  });
  return {
    open: () => {
      opened += 1;
      const request: { result: unknown; onsuccess?: () => void } = { result: connection(opened === 1) };
      queueMicrotask(() => request.onsuccess?.());
      return request;
    },
  } as unknown as IDBFactory;
}

describe("the store of photos", () => {
  test("DEVICE-005 a write on a connection that the browser closed is made on a new one", async () => {
    const written: unknown[] = [];
    const factory = closingFactory(written);
    const store = browserPhotoStore(() => factory);

    await store.put(RECORD);

    expect(written).toEqual([RECORD]);
    expect(takeFaults()).toEqual([]);
  });

  test("FAULT-001 a browser that refuses its database is told, and the app goes on", async () => {
    const store = browserPhotoStore(() => {
      throw new DOMException("The database is switched off.", "SecurityError");
    });

    await store.put(RECORD);
    await store.delete(RECORD.id);

    await expect(store.all()).resolves.toEqual([]);
    expect(takeFaults()).toEqual([
      { kind: "storageRefused", action: "write", error: "SecurityError" },
      { kind: "storageRefused", action: "remove", error: "SecurityError" },
      { kind: "storageRefused", action: "read", error: "SecurityError" },
    ]);
  });
});
