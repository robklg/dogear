// The mock API for development without a core server: `make run-web`. The
// household answers the requests of the app; the generated handlers answer
// the rest of the HTTP contract.
import { http, passthrough } from "msw";
import { setupWorker } from "msw/browser";

import { mockApiHandlers } from "./handlers";
import { mockHouseholdHandlers } from "./household";

// A page of the app has the path of an operation of the core server, such as /account.
// The worker leaves the loading of a page to the development server.
const pages = http.get("*", ({ request }) => (request.mode === "navigate" ? passthrough() : undefined));

export async function startMockApi(): Promise<void> {
  await setupWorker(pages, ...mockHouseholdHandlers(sessionStorage), ...mockApiHandlers()).start({
    onUnhandledFrame: "bypass",
  });
}
