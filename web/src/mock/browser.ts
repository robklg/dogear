// The mock API for development without a core server: `make run-web`.
import { setupWorker } from "msw/browser";

import { mockApiHandlers } from "./handlers";

export async function startMockApi(): Promise<void> {
  await setupWorker(...mockApiHandlers()).start({ onUnhandledFrame: "bypass" });
}
