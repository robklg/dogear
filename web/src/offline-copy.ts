// Has the browser keep a copy of the app, with the service worker of
// src/service-worker. main.tsx calls it in a built app.
import { attemptOptional } from "./logic";

/** The part of the browser's service workers that the app uses. */
export type ServiceWorkers = Pick<ServiceWorkerContainer, "register">;

/** How the app was built. */
export interface BuildSettings {
  readonly PROD: boolean;
  readonly VITE_MOCK_API?: string;
}

/**
 * Keep a copy of the app on the device, and look for a new version. A browser
 * without service workers, as over plain HTTP, gives undefined and keeps none.
 * The development server writes no service worker, and the mock API answers
 * through one of its own.
 */
export async function keepOfflineCopy(
  serviceWorkers: ServiceWorkers | undefined,
  { PROD, VITE_MOCK_API }: BuildSettings,
): Promise<void> {
  if (PROD && VITE_MOCK_API !== "true") {
    // Without a network the browser throws a TypeError. It throws the same for a service worker that does not
    // start, which web/flows/offline-start.spec.ts would find.
    await attemptOptional(async () => serviceWorkers?.register("/sw.js"), undefined, ["TypeError"]);
  }
}
