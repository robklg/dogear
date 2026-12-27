import { render } from "preact";

import * as api from "./api";
import "./app.css";
import "./themes/index.css";
import { browserCoverPixels } from "./cover-pixels";
import { browserCoverStore } from "./cover-store";
import { uuidSource } from "./logic";
import { isTheme } from "./logic/themes";
import { browserHistory } from "./history";
import { keepOfflineCopy } from "./offline-copy";
import { browserPhotoScaler } from "./photo-scaler";
import { browserPhotoStore } from "./photo-store";
import { startApp } from "./start";
import { pageTheme, paperOf } from "./theme";
import { followKeyboard } from "./viewport";

async function start(): Promise<void> {
  const root = document.getElementById("app");
  if (import.meta.env.DEV && location.pathname === "/gallery" && root !== null) {
    const { Gallery } = await import("./gallery/Gallery");
    const chosen = new URLSearchParams(location.search).get("theme");
    render(<Gallery {...(isTheme(chosen) ? { themes: [chosen] } : {})} />, root);
    return;
  }
  if (import.meta.env.VITE_MOCK_API === "true") {
    const { startMockApi } = await import("./mock/browser");
    await startMockApi();
  }
  // The page lives as long as the app, so nothing stops it.
  if (window.visualViewport !== null) {
    followKeyboard(window.visualViewport, window, document.documentElement);
  }
  startApp({
    api,
    covers: { ofBook: api.bookCoverUrl, ofCandidate: api.catalogueCoverUrl },
    photos: browserPhotoScaler({
      createImage: () => new Image(),
      createCanvas: () => document.createElement("canvas"),
      urls: URL,
    }),
    photoStore: browserPhotoStore(() => indexedDB),
    // Over plain HTTP the window has no caches, whatever its type says.
    coverStore: browserCoverStore(() => (window as Partial<Window & typeof globalThis>).caches, api.bookCoverUrl),
    coverPixels: browserCoverPixels({
      createImage: () => new Image(),
      createCanvas: () => document.createElement("canvas"),
    }),
    events: window,
    timers: window,
    // A browser that blocks its storage refuses each call, and the app tells it.
    storage: {
      getItem: (key) => localStorage.getItem(key),
      setItem: (key, value) => {
        localStorage.setItem(key, value);
      },
      removeItem: (key) => {
        localStorage.removeItem(key);
      },
    },
    history: browserHistory(window),
    languages: navigator.languages,
    isVisible: () => document.visibilityState === "visible",
    page: document.documentElement,
    showTheme: pageTheme(
      document.documentElement,
      document.querySelectorAll('meta[name="theme-color"]'),
      paperOf(document),
    ),
    root,
    now: () => Date.now(),
    // Over plain HTTP on a home network the browser offers no randomUUID.
    newId: uuidSource(crypto),
    recordFault: (fault) => {
      // A flow test fails on a line that starts like this one: web/flows/app.ts.
      console.error("Dogear fault", fault);
    },
    reload: () => {
      location.reload();
    },
  });
  await keepOfflineCopy((navigator as Partial<Navigator>).serviceWorker, import.meta.env);
}

void start();
