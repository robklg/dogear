// Keeps the covers of books in a cache of the browser, under the address that
// a picture asks for: the service worker answers from it (src/service-worker).
import { attemptOptional, type CoverStore } from "./logic";

const COVERS = "dogear-covers";

/**
 * The store of covers of a browser. `caches` gives the caches of the page, or
 * undefined where the browser has none: over plain HTTP.
 */
export function browserCoverStore(
  caches: () => CacheStorage | undefined,
  addressOf: (bookId: string) => string,
): CoverStore {
  /** The result of a call on the cache, or `otherwise` when there is no cache or it refuses. */
  async function onCache<Result>(call: (cache: Cache) => Promise<Result>, otherwise: Result): Promise<Result> {
    return attemptOptional(async () => {
      const cache = await caches()?.open(COVERS);
      return cache === undefined ? otherwise : call(cache);
    }, otherwise);
  }

  return {
    kept: async () =>
      onCache<readonly string[] | null>(async (cache) => {
        const requests = await cache.keys();
        // The identifier stands between the parts of the address that every cover has.
        const [before = "", after = ""] = addressOf("|").split("|");
        return requests.map(({ url }) => {
          const { pathname } = new URL(url);
          return pathname.slice(before.length, pathname.length - after.length);
        });
      }, null),
    put: async (bookId, cover) => onCache(async (cache) => cache.put(addressOf(bookId), new Response(cover)), undefined),
    remove: async (bookId) => {
      await onCache(async (cache) => cache.delete(addressOf(bookId)), false);
    },
  };
}
