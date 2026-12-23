// The copy of the browser app on the device, which opens without a network.
// index.ts connects it to the events of the service worker. Neither imports a
// module of the app: the build then writes the service worker as one file.

/** One build of the browser app, as service-worker-plugin.ts writes it into the service worker. */
export interface Build {
  /** Differs between any two builds. */
  readonly version: string;
  /** The address of each file, from the root of the site. */
  readonly files: readonly string[];
  /** The script that the page of this build starts. */
  readonly script: string;
}

/** What the decision needs of a request. */
export type AskedRequest = Pick<Request, "method" | "mode" | "url">;

export interface ShellPorts {
  readonly caches: CacheStorage;
  readonly fetch: (request: RequestInfo, init?: RequestInit) => Promise<Response>;
  /** The origin of the site, such as https://example.org. */
  readonly origin: string;
  readonly build: Build;
}

export interface Shell {
  /** Keep every file of the build. It fails when one is missing, and then keeps none. */
  readonly install: () => Promise<void>;
  /** Remove the copies of earlier builds, apart from the last one. */
  readonly activate: () => Promise<void>;
  /** The answer to a request, or null for a request that the browser makes itself. */
  readonly answer: (request: AskedRequest) => Promise<Response> | null;
}

const SHELL_CACHE = "dogear-shell-";
const PAGE = "/index.html";
/** The files below it are named after their content, so those of two builds do not mix. */
const NAMED_BY_CONTENT = "/assets/";
const COVER_OF_BOOK = /^\/api\/books\/[^/]+\/cover$/;
// As in nginx.conf: a path of the app has no file extension.
const FILE = /\.[^/]+$/;

export function createShell({ caches, fetch, origin, build }: ShellPorts): Shell {
  const cacheName = `${SHELL_CACHE}${build.version}`;
  const addressOf = (path: string): string => `${origin}${path}`;

  async function fetched(path: string): Promise<readonly [string, Response]> {
    // Past the HTTP cache, which may hold the page of an earlier build.
    const response = await fetch(addressOf(path), { cache: "reload" });
    // A browser refuses a page that came by way of a redirect.
    if (!response.ok || response.redirected) {
      throw new Error(`The file ${path} of the build is not served.`);
    }
    return [path, response];
  }

  async function install(): Promise<void> {
    const files = await Promise.all(build.files.map(fetched));
    const page = files.find(([path]) => path === PAGE)?.[1];
    // During a deployment the site can serve the page of one build and the service worker of another.
    if (page === undefined || !(await page.clone().text()).includes(build.script)) {
      throw new Error("The page that is served is of another build.");
    }
    let whole = false;
    try {
      const cache = await caches.open(cacheName);
      await Promise.all(files.map(async ([path, response]) => cache.put(addressOf(path), response)));
      whole = true;
    } finally {
      if (!whole) {
        await caches.delete(cacheName);
      }
    }
  }

  /** The kept answer, of one cache or of any. The network gives one that the browser removed or cannot read. */
  async function keptOr(address: string, request: AskedRequest, from: MultiCacheQueryOptions = {}): Promise<Response> {
    const [kept] = await Promise.allSettled([caches.match(address, { ignoreVary: true, ...from })]);
    return (kept.status === "fulfilled" ? kept.value : undefined) ?? fetch(request as Request);
  }

  return {
    install,
    activate: async () => {
      const names = await caches.keys();
      // The names come in the order in which the caches were made. The last one before this build stays: a page
      // that is loading at this moment still asks for its script.
      const earlier = names.filter((name) => name.startsWith(SHELL_CACHE) && name !== cacheName);
      await Promise.all(earlier.slice(0, -1).map(async (name) => caches.delete(name)));
    },
    answer: (request): Promise<Response> | null => {
      const { origin: asked, pathname } = new URL(request.url);
      if (request.method !== "GET" || asked !== origin) {
        return null;
      }
      if (build.files.includes(pathname)) {
        return keptOr(addressOf(pathname), request, { cacheName });
      }
      if (pathname.startsWith(NAMED_BY_CONTENT) || COVER_OF_BOOK.test(pathname)) {
        return keptOr(addressOf(pathname), request);
      }
      const isPage = request.mode === "navigate" && !pathname.startsWith("/api/") && !FILE.test(pathname);
      return isPage ? keptOr(addressOf(PAGE), request, { cacheName }) : null;
    },
  };
}
