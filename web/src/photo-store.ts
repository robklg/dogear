// Keeps the photos of pages in IndexedDB, which holds bytes and more of them
// than localStorage. A refusal is reported as a fault and no call fails.
import { attemptStorage, type PhotoStore } from "./logic";

const DATABASE = "dogear";
const PHOTOS = "photos";
const VERSION = 1;

/** What a request of the database failed with; a browser can give none. */
function failureOf(error: DOMException | null): Error {
  return error ?? new Error("The database gave no error.");
}

async function open(factory: () => IDBFactory): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = factory().open(DATABASE, VERSION);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(PHOTOS, { keyPath: "id" });
    };
    request.onsuccess = () => {
      const database = request.result;
      // A later version of the app may upgrade the database while this page is open.
      database.onversionchange = () => {
        database.close();
      };
      resolve(database);
    };
    request.onerror = () => {
      reject(failureOf(request.error));
    };
  });
}

/** The store of photos of a browser. `factory` gives `indexedDB`, which a browser can refuse to hand out. */
export function browserPhotoStore(factory: () => IDBFactory): PhotoStore {
  let database: Promise<IDBDatabase> | null = null;

  /** The result of one request in its own transaction, once the transaction is committed. */
  async function run<Result>(
    mode: IDBTransactionMode,
    request: (store: IDBObjectStore) => IDBRequest<Result>,
  ): Promise<Result> {
    // Every call waits for the same database, so transactions start in the order of the calls.
    database ??= open(factory);
    const opened = await database;
    return new Promise((resolve, reject) => {
      const transaction = opened.transaction(PHOTOS, mode);
      const asked = request(transaction.objectStore(PHOTOS));
      transaction.oncomplete = () => {
        resolve(asked.result);
      };
      transaction.onabort = () => {
        reject(failureOf(transaction.error));
      };
    });
  }

  // A browser can close a connection, such as one of a page in the background: the next call opens another.
  async function attempt<Result>(
    action: "read" | "write" | "remove",
    call: () => Promise<Result>,
    otherwise: Result,
  ): Promise<Result> {
    return attemptStorage(
      action,
      call,
      () => {
        database = null;
      },
      otherwise,
    );
  }

  return {
    put: async (record) => {
      await attempt("write", async () => run("readwrite", (store) => store.put(record)), undefined);
    },
    delete: async (id) => {
      await attempt("remove", async () => run("readwrite", (store) => store.delete(id)), undefined);
    },
    all: async () => attempt<readonly unknown[]>("read", async () => run("readonly", (store) => store.getAll()), []),
  };
}
