import * as api from "./api";
import "./app.css";
import { startApp } from "./start";

async function start(): Promise<void> {
  if (import.meta.env.VITE_MOCK_API === "true") {
    const { startMockApi } = await import("./mock/browser");
    await startMockApi();
  }
  startApp({
    api,
    events: window,
    timers: window,
    storage: localStorage,
    languages: navigator.languages,
    page: document.documentElement,
    root: document.getElementById("app"),
    now: () => Date.now(),
    newId: () => crypto.randomUUID(),
  });
}

void start();
