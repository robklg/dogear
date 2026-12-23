// Builds the service worker of the browser app as /sw.js, and writes into it
// which files the build holds.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";

import type { Build } from "./src/service-worker/shell";

const WORKER = "sw.js";
/** Files that a build writes and the app does not need. The image leaves out the worker of the mock API. */
const LEFT_OUT: readonly string[] = [WORKER, "mockServiceWorker.js"];
/** The name in the service worker that stands for its build. */
const PLACE = "DOGEAR_BUILD";

type Content = string | Uint8Array;

/** The build of these files, by their path below the root of the site. `worker` is the code of the service worker. */
export function buildOf(files: ReadonlyMap<string, Content>, script: string, worker: string): Build {
  const held = [...files].filter(([path]) => !LEFT_OUT.includes(path)).sort(([one], [other]) => (one < other ? -1 : 1));
  const hash = createHash("sha256").update(worker);
  for (const [path, content] of held) {
    hash.update(`\0${path}\0`).update(content);
  }
  return { version: hash.digest("hex").slice(0, 16), files: held.map(([path]) => `/${path}`), script: `/${script}` };
}

/** The code of the service worker with its build in it. */
export function withBuild(worker: string, build: Build): string {
  if (!worker.includes(PLACE)) {
    throw new Error(`The service worker has no place for ${PLACE}.`);
  }
  return worker.replaceAll(PLACE, () => JSON.stringify(build));
}

function filesBelow(directory: string): Map<string, Content> {
  const entries = readdirSync(directory, { recursive: true, withFileTypes: true }).filter((entry) => entry.isFile());
  return new Map(
    entries.map((entry) => {
      const file = join(entry.parentPath, entry.name);
      return [file.slice(directory.length + 1).replaceAll("\\", "/"), readFileSync(file)];
    }),
  );
}

export function serviceWorker(): Plugin {
  let publicDirectory = "";
  return {
    name: "dogear-service-worker",
    apply: "build",
    config: () => ({
      build: {
        rolldownOptions: {
          input: { index: "index.html", sw: "src/service-worker/index.ts" },
          output: { entryFileNames: ({ name }) => (name === "sw" ? WORKER : "assets/[name]-[hash].js") },
        },
      },
    }),
    configResolved: ({ publicDir }) => {
      publicDirectory = publicDir;
    },
    generateBundle: {
      // After Vite has added the page.
      order: "post",
      handler: (_options, bundle) => {
        const files = filesBelow(publicDirectory);
        for (const [path, output] of Object.entries(bundle)) {
          files.set(path, output.type === "chunk" ? output.code : output.source);
        }
        const worker = bundle[WORKER];
        const app = Object.values(bundle).find((output) => output.type === "chunk" && output.name === "index" && output.isEntry);
        if (worker?.type !== "chunk" || worker.imports.length > 0 || app === undefined || !files.has("index.html")) {
          throw new Error("The build lacks its page, its script or a service worker of one file.");
        }
        worker.code = withBuild(worker.code, buildOf(files, app.fileName, worker.code));
      },
    },
  };
}
