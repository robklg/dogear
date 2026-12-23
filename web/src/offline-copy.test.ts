import { expect, test } from "vitest";

import { takeFaults } from "./logic";
import { keepOfflineCopy, type ServiceWorkers } from "./offline-copy";

const production = { PROD: true, VITE_MOCK_API: "false" };

/** The service workers of a browser that answers a registration in this way. */
function serviceWorkers(answer: () => Promise<unknown>): { readonly container: ServiceWorkers; readonly registered: string[] } {
  const registered: string[] = [];
  const register = async (script: string): Promise<unknown> => {
    registered.push(script);
    return answer();
  };
  return { container: { register } as unknown as ServiceWorkers, registered };
}

test.each([
  ["a built app", production, ["/sw.js"]],
  ["a built app without a setting of the mock API", { PROD: true }, ["/sw.js"]],
  ["the development server", { PROD: false }, []],
  ["the mock API", { PROD: true, VITE_MOCK_API: "true" }, []],
])("SHELL-002 %s registers the service worker at the root of the site only where the build holds it", async (_name, build, scripts) => {
  const { container, registered } = serviceWorkers(async () => Promise.resolve({}));

  await keepOfflineCopy(container, build);

  expect(registered).toEqual(scripts);
});

test("SHELL-002 a browser without service workers keeps no copy, and that is no fault", async () => {
  await keepOfflineCopy(undefined, production);

  expect(takeFaults()).toEqual([]);
});

test.each([
  ["the network is away", new TypeError("Failed to fetch.")],
  ["a setting forbids it", new DOMException("Not allowed.", "SecurityError")],
])("SHELL-002 a registration that fails because %s is no fault", async (_name, error) => {
  await keepOfflineCopy(serviceWorkers(async () => Promise.reject(error)).container, production);

  expect(takeFaults()).toEqual([]);
});

test("FAULT-001 a registration that fails by a defect is a fault", async () => {
  await keepOfflineCopy(serviceWorkers(async () => Promise.reject(new RangeError("A defect."))).container, production);

  expect(takeFaults()).toMatchObject([{ kind: "uncaught", error: "RangeError" }]);
});
