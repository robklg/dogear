// The mock API for development without a core server: `make run-web`.
import { setupWorker } from "msw/browser";

import { getDogearMock } from "../api/generated/client.msw";

export async function startMockApi(): Promise<void> {
  await setupWorker(...getDogearMock()).start({ onUnhandledFrame: "bypass" });
}
