// The mock API for development without a core server: `make run-web`. The
// household answers the requests of the app; the generated handlers answer
// the rest of the HTTP contract.
import { setupWorker } from "msw/browser";

import { mockApiHandlers } from "./handlers";
import { mockHouseholdHandlers } from "./household";

export async function startMockApi(): Promise<void> {
  await setupWorker(...mockHouseholdHandlers(sessionStorage), ...mockApiHandlers()).start({ onUnhandledFrame: "bypass" });
}
