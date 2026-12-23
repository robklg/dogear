// The service worker of the browser app: it connects shell.ts to its events.
import { createShell, type Build } from "./shell";

// service-worker-plugin.ts writes the build in the place of this name.
declare const DOGEAR_BUILD: Build;

// The library of the page has no types for the inside of a service worker.
interface WorkerEvent extends Event {
  readonly waitUntil: (work: Promise<unknown>) => void;
}

interface RequestEvent extends Event {
  readonly request: Request;
  readonly respondWith: (answer: Promise<Response>) => void;
}

interface WorkerScope {
  readonly skipWaiting: () => Promise<void>;
  readonly clients: { readonly claim: () => Promise<void> };
}

const scope = globalThis as unknown as WorkerScope;
const shell = createShell({
  caches,
  fetch: async (request, init) => fetch(request, init),
  origin: location.origin,
  build: DOGEAR_BUILD,
});

addEventListener("install", (event) => {
  (event as WorkerEvent).waitUntil(shell.install().then(async () => scope.skipWaiting()));
});

// An open page has loaded the script of its build, or finds it in the copy of the build before this one.
addEventListener("activate", (event) => {
  (event as WorkerEvent).waitUntil(shell.activate().then(async () => scope.clients.claim()));
});

addEventListener("fetch", (event) => {
  const { request, respondWith } = event as RequestEvent;
  const answer = shell.answer(request);
  if (answer !== null) {
    respondWith.call(event, answer);
  }
});
