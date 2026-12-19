import { render } from "preact";

import { isServerHealthy } from "./api";
import { App } from "./components/App";
import { createServerStatus } from "./logic/server-status";
import { locale, localeFor } from "./messages";

async function start(): Promise<void> {
  if (import.meta.env.VITE_MOCK_API === "true") {
    const { startMockApi } = await import("./mock/browser");
    await startMockApi();
  }
  locale.value = localeFor(navigator.languages);
  const status = createServerStatus();
  const root = document.getElementById("app");
  if (root === null) {
    throw new Error("index.html has no element with the id app");
  }
  render(<App status={status} />, root);
  await status.check(isServerHealthy);
}

void start();
