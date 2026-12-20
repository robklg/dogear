import { render } from "preact";

import {
  getAccount,
  isServerHealthy,
  signIn,
  signOut,
  startReadingSession,
  stopReading,
  submitSummary,
} from "./api";
import { App } from "./components/App";
import { createLogic } from "./logic";
import { createServerStatus } from "./logic/server-status";
import { locale, localeFor } from "./messages";

const TICK_MILLISECONDS = 1_000;

async function start(): Promise<void> {
  if (import.meta.env.VITE_MOCK_API === "true") {
    const { startMockApi } = await import("./mock/browser");
    await startMockApi();
  }
  locale.value = localeFor(navigator.languages);
  const status = createServerStatus();
  const logic = createLogic({
    api: { signIn, signOut, getAccount, startReadingSession, stopReading, submitSummary },
    storage: localStorage,
    clock: { now: () => Date.now() },
    scheduler: {
      schedule: (task, delayMilliseconds) => {
        const timer = setTimeout(task, delayMilliseconds);
        return () => {
          clearTimeout(timer);
        };
      },
    },
    newId: () => crypto.randomUUID(),
  });
  window.addEventListener("online", () => void logic.wake());
  // Fires when another tab of this browser changed the storage.
  window.addEventListener("storage", (event) => void logic.storageChanged(event.key));
  // A page in the back/forward cache receives no storage events.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      void logic.storageChanged(null);
    }
  });
  setInterval(logic.reading.tick, TICK_MILLISECONDS);
  const root = document.getElementById("app");
  if (root === null) {
    throw new Error("index.html has no element with the id app");
  }
  render(<App status={status} />, root);
  await Promise.all([status.check(isServerHealthy), logic.wake()]);
}

void start();
