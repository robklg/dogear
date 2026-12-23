import { expect, test } from "vitest";

import { createShell, type AskedRequest, type Build, type Shell } from "./shell";

const origin = "https://dogear.example";
const script = "/assets/index-1.js";
const files = ["/index.html", script, "/assets/index-1.css", "/assets/lexend-1.woff2", "/icon.svg", "/manifest.webmanifest"];
const build: Build = { version: "one", files, script };
const laterScript = "/assets/index-2.js";
const later: Build = { version: "two", files: ["/index.html", laterScript], script: laterScript };

/** The caches of a browser, which outlive a service worker. */
interface FakeCaches {
  readonly storage: CacheStorage;
  readonly names: () => string[];
  /** The browser cannot read its caches any more. */
  readonly breakDown: () => void;
  /** The browser has no room for another file. */
  readonly fillUp: () => void;
}

function fakeCaches(): FakeCaches {
  const caches = new Map<string, Map<string, Response>>();
  let broken = false;
  let full = false;
  const cacheOf = (kept: Map<string, Response>): Pick<Cache, "match" | "put"> => ({
    match: async (address) => Promise.resolve(kept.get(address as string)?.clone()),
    put: async (address, response) => {
      if (full) {
        throw new DOMException("The storage is full.", "QuotaExceededError");
      }
      kept.set(address as string, response);
      return Promise.resolve();
    },
  });
  const open = (name: string): Map<string, Response> => {
    const kept = caches.get(name) ?? new Map<string, Response>();
    caches.set(name, kept);
    return kept;
  };
  const storage = {
    open: async (name: string) => Promise.resolve(cacheOf(open(name))),
    keys: async () => Promise.resolve([...caches.keys()]),
    delete: async (name: string) => Promise.resolve(caches.delete(name)),
    match: async (address: string, { cacheName }: MultiCacheQueryOptions = {}) => {
      if (broken) {
        throw new DOMException("The caches cannot be read.", "UnknownError");
      }
      const asked = [...caches].filter(([name]) => cacheName === undefined || name === cacheName);
      const kept = asked.map(([, cache]) => cache).map((cache) => cache.get(address)).find((response) => response !== undefined);
      return Promise.resolve(kept?.clone());
    },
  } as unknown as CacheStorage;
  return {
    storage,
    names: () => [...caches.keys()],
    breakDown: () => {
      broken = true;
    },
    fillUp: () => {
      full = true;
    },
  };
}

/** A server of the browser app: the text of each path. A path without a text gives 404. */
function serverOf({ files: served, script: named }: Build): Map<string, string> {
  return new Map(served.map((path) => [path, path === "/index.html" ? `<script src="${named}"></script>` : `kept ${path}`]));
}

interface Network {
  served: Map<string, string>;
  down: boolean;
  /** A path that the server answers by way of a redirect. */
  redirected?: string;
  /** How each request treats the HTTP cache, in order. */
  readonly cacheModes: (RequestCache | undefined)[];
}

function shellOn(caches: FakeCaches, network: Network, of: Build = build): Shell {
  return createShell({
    caches: caches.storage,
    fetch: async (request, init) => {
      network.cacheModes.push(init?.cache);
      if (network.down) {
        throw new TypeError("The network is down.");
      }
      const { pathname } = new URL(typeof request === "string" ? request : request.url);
      const text = network.served.get(pathname);
      const response = new Response(text ?? "", { status: text === undefined ? 404 : 200 });
      return Promise.resolve(Object.defineProperty(response, "redirected", { value: network.redirected === pathname }));
    },
    origin,
    build: of,
  });
}

const page = (path: string): AskedRequest => ({ method: "GET", mode: "navigate", url: `${origin}${path}` });
const file = (path: string): AskedRequest => ({ method: "GET", mode: "no-cors", url: `${origin}${path}` });

async function textOf(answer: Promise<Response> | null): Promise<string | undefined> {
  return (await answer)?.text();
}

async function installed(): Promise<{ readonly caches: FakeCaches; readonly network: Network; readonly shell: Shell }> {
  const caches = fakeCaches();
  const network: Network = { served: serverOf(build), down: false, cacheModes: [] };
  const shell = shellOn(caches, network);
  await shell.install();
  await shell.activate();
  return { caches, network, shell };
}

test("SHELL-003 the files of a version are fetched past the HTTP cache, which may hold an earlier page", async () => {
  const { network } = await installed();

  expect(network.cacheModes).toEqual(files.map(() => "reload"));
});

test.each(["/", "/account", "/books/find", "/?from=home"])(
  "SHELL-002 without a network the address %s gives the kept page",
  async (path) => {
    const { network, shell } = await installed();
    network.down = true;

    expect(await textOf(shell.answer(page(path)))).toContain(script);
  },
);

test.each(files.slice(1))("SHELL-002 without a network the app gets its file %s", async (path) => {
  const { network, shell } = await installed();
  network.down = true;

  expect(await textOf(shell.answer(file(path)))).toBe(`kept ${path}`);
});

test.each([
  ["a write", { ...file("/index.html"), method: "POST" }],
  ["the books of the core server", file("/api/books")],
  ["an address of the core server in the address bar", page("/api/books")],
  ["another origin", { ...file(script), url: `https://elsewhere.example${script}` }],
  ["a file that the build does not hold", file("/robots.txt")],
  ["such a file in the address bar", page("/robots.txt")],
  ["the cover of a candidate", file("/api/catalogue-covers/1")],
] as const)("SHELL-002 %s is left to the browser", async (_name, request) => {
  const { shell } = await installed();

  expect(shell.answer(request)).toBeNull();
});

test("SHELL-002 a copy that the browser removed is asked of the network", async () => {
  const { caches, shell } = await installed();
  await Promise.all(caches.names().map(async (name) => caches.storage.delete(name)));

  expect(await textOf(shell.answer(file(script)))).toBe(`kept ${script}`);
});

test("SHELL-002 caches that the browser cannot read do not keep the app from the network", async () => {
  const { caches, shell } = await installed();
  caches.breakDown();

  expect(await textOf(shell.answer(file(script)))).toBe(`kept ${script}`);
});

test("DEVICE-010 the kept cover of a book is shown without a network, and another is asked of the core server", async () => {
  const { caches, network, shell } = await installed();
  const covers = await caches.storage.open("covers");
  await covers.put(`${origin}/api/books/1/cover`, new Response("a kept cover"));
  network.served.set("/api/books/2/cover", "a cover of the core server");

  expect(await textOf(shell.answer(file("/api/books/2/cover")))).toBe("a cover of the core server");
  network.down = true;
  expect(await textOf(shell.answer(file("/api/books/1/cover")))).toBe("a kept cover");
});

test("SHELL-003 a new version answers once it is whole, also with the script for a page that was loading", async () => {
  const { caches, network } = await installed();
  network.served = serverOf(later);
  const next = shellOn(caches, network, later);

  await next.install();
  await next.activate();
  network.down = true;

  expect(await textOf(next.answer(page("/")))).toContain(laterScript);
  expect(await textOf(next.answer(file(laterScript)))).toBe(`kept ${laterScript}`);
  expect(await textOf(next.answer(file(script)))).toBe(`kept ${script}`);
});

test("SHELL-003 the device keeps this version and the one before it, and the covers", async () => {
  const { caches, network } = await installed();
  await caches.storage.open("covers");
  for (const version of ["two", "three"]) {
    network.served = serverOf(later);
    const next = shellOn(caches, network, { ...later, version });
    await next.install();
    await next.activate();
  }

  expect(caches.names()).toEqual(["covers", "dogear-shell-two", "dogear-shell-three"]);
});

test.each([
  [
    "a file is missing",
    (network: Network) => {
      network.served.delete(laterScript);
    },
  ],
  [
    "the page is of another version",
    (network: Network) => {
      network.served.set("/index.html", `<script src="${script}"></script>`);
    },
  ],
  [
    "a file comes by way of a redirect",
    (network: Network) => {
      network.redirected = laterScript;
    },
  ],
  [
    "the network fails",
    (network: Network) => {
      network.down = true;
    },
  ],
] as const)("SHELL-003 while %s the earlier copy stays and answers", async (_name, spoil) => {
  const { caches, network, shell } = await installed();
  network.served = serverOf(later);
  spoil(network);

  await expect(shellOn(caches, network, later).install()).rejects.toThrow();
  network.down = true;

  expect(caches.names()).toHaveLength(1);
  expect(await textOf(shell.answer(page("/")))).toContain(script);
});

test("SHELL-003 a device without room for the new version keeps the earlier one, and no part of the new", async () => {
  const { caches, network, shell } = await installed();
  network.served = serverOf(later);
  caches.fillUp();

  await expect(shellOn(caches, network, later).install()).rejects.toThrow();
  network.down = true;

  expect(caches.names()).toHaveLength(1);
  expect(await textOf(shell.answer(page("/")))).toContain(script);
});
