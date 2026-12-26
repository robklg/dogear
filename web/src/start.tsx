// The app in a page of the browser: the logic on the parts of the browser,
// and the components on the logic. main.tsx passes the browser in.
import { effect } from "@preact/signals";
import { render } from "preact";

import { App } from "./components/App";
import { FaultBoundary } from "./components/FaultBoundary";
import {
  createLogic,
  faultOf,
  faults,
  languageOfApp,
  reportFault,
  type Fault,
  type KeyValueStorage,
  type Logic,
  type LogicPorts,
  type Theme,
  type UuidSource,
} from "./logic";
import { followLocale, locale, localeFor } from "./messages";

const TICK_MILLISECONDS = 1_000;

/** The timers of the window. */
export interface BrowserTimers {
  setTimeout: (task: () => void, milliseconds: number) => number;
  clearTimeout: (timer: number) => void;
  setInterval: (task: () => void, milliseconds: number) => number;
  clearInterval: (timer: number) => void;
}

/** What the app uses of the browser. */
export interface Browser {
  readonly api: LogicPorts["api"];
  readonly covers: LogicPorts["covers"];
  /** Scales the photo of a cover. */
  readonly photos: LogicPorts["photos"];
  readonly photoStore: LogicPorts["photoStore"];
  readonly coverStore: LogicPorts["coverStore"];
  /** Reads the pixels of a cover. */
  readonly coverPixels: LogicPorts["coverPixels"];
  /** The window, for its events. */
  readonly events: Pick<Window, "addEventListener">;
  readonly timers: BrowserTimers;
  readonly storage: KeyValueStorage;
  readonly history: LogicPorts["history"];
  /** The languages that the person prefers, the most preferred first. */
  readonly languages: readonly string[];
  /** Whether the person sees the page. */
  readonly isVisible: () => boolean;
  /** The root element of the document, which carries its language. */
  readonly page: { lang: string };
  /** Show the page in a theme of the app, or in that of the device with null. */
  readonly showTheme: (theme: Theme | null) => void;
  /** The element that the app renders in. */
  readonly root: Element | null;
  /** The current moment in milliseconds since the epoch. */
  readonly now: () => number;
  readonly newId: UuidSource;
  /** Keep the record of a fault where a person who maintains the app finds it. */
  readonly recordFault: (fault: Fault) => void;
  /** Load the page again. */
  readonly reload: () => void;
}

export interface StartedApp {
  readonly logic: Logic;
  /** Take the app off the page and stop following the browser. */
  readonly stop: () => void;
}

export function startApp(browser: Browser): StartedApp {
  const { events, timers, root } = browser;
  if (root === null) {
    throw new Error("The document has no element for the app.");
  }
  const listening = new AbortController();
  const { signal } = listening;
  // The fault boundary, before anything else can fail: every error that no
  // code handles and every fault that a module reports is recorded once.
  events.addEventListener(
    "error",
    (event) => {
      reportFault(faultOf(event.error));
    },
    { signal },
  );
  events.addEventListener(
    "unhandledrejection",
    (event) => {
      reportFault(faultOf(event.reason));
    },
    { signal },
  );
  let recorded = 0;
  const stopRecording = faults.subscribe((all) => {
    all.slice(recorded).forEach(browser.recordFault);
    recorded = all.length;
  });
  const browserLocale = localeFor(browser.languages);
  const logic = createLogic({
    api: browser.api,
    covers: browser.covers,
    photos: browser.photos,
    photoStore: browser.photoStore,
    coverStore: browser.coverStore,
    coverPixels: browser.coverPixels,
    storage: browser.storage,
    history: browser.history,
    clock: { now: browser.now },
    scheduler: {
      schedule: (task, delayMilliseconds) => {
        const timer = timers.setTimeout(task, delayMilliseconds);
        return () => {
          timers.clearTimeout(timer);
        };
      },
    },
    newId: browser.newId,
    bookLanguage: languageOfApp(browserLocale),
    reload: browser.reload,
  });
  // Set before the first render, so no text appears in another language.
  const stopChoosingLocale = effect(() => {
    locale.value = localeFor([logic.appLanguage.value]);
  });
  const stopShowingTheme = effect(() => {
    browser.showTheme(logic.theme.value);
  });
  // Assistive technology reads the text in the language of the document.
  const stopFollowingLocale = followLocale(browser.page);
  events.addEventListener("online", () => void logic.wake(), { signal });
  // The person returns to the app: meanwhile another device can have gone on with a reading session.
  events.addEventListener(
    "visibilitychange",
    () => {
      if (browser.isVisible()) {
        void logic.wake();
      }
    },
    { signal },
  );
  // Fires when another tab of this browser changed the storage.
  events.addEventListener("storage", (event) => void logic.storageChanged(event.key), { signal });
  // Back and forward of the browser, and every other move through its history.
  events.addEventListener("popstate", logic.navigation.follow, { signal });
  // A page in the back/forward cache receives no storage events.
  events.addEventListener(
    "pageshow",
    (event) => {
      if (event.persisted) {
        void logic.storageChanged(null);
      }
    },
    { signal },
  );
  const ticking = timers.setInterval(logic.reading.tick, TICK_MILLISECONDS);
  render(
    <FaultBoundary reload={browser.reload}>
      <App logic={logic} />
    </FaultBoundary>,
    root,
  );
  void logic.wake();
  return {
    logic,
    stop: () => {
      listening.abort();
      stopRecording();
      timers.clearInterval(ticking);
      stopChoosingLocale();
      stopFollowingLocale();
      stopShowingTheme();
      render(null, root);
    },
  };
}
