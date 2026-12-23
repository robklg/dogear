import { screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { reportFault, takeFaults, type Account, type Fault } from "./logic";
import { locale } from "./messages";
import { startApp, type BrowserTimers, type StartedApp } from "./start";
import { bookworm, follow, fox, heading, openFindBook, press, said } from "./test/app";
import { fakeClock, fakeCoreServer, fakeCoverStore, fakeCovers, fakePhotoScaler, fakePhotoStore, fakeHistory, fakeStorage, fakeUuidSource, settled, type FakeCoreServer, type FakeHistory } from "./test/fakes";

interface FakeTimers extends BrowserTimers {
  /** The waits of the tasks that run once, in the order in which they were set. */
  readonly waits: () => number[];
  /** The periods of the tasks that repeat. */
  readonly periods: () => number[];
  /** Run every task that waits to run once, as if its wait had passed. */
  readonly runOnce: () => void;
  /** Run every task that repeats, as if its period had passed. */
  readonly runRepeating: () => void;
}

function fakeTimers(): FakeTimers {
  const once = new Map<number, { readonly task: () => void; readonly wait: number }>();
  const repeating = new Map<number, { readonly task: () => void; readonly period: number }>();
  let timers = 0;
  return {
    setTimeout: (task, wait) => {
      timers += 1;
      once.set(timers, { task, wait });
      return timers;
    },
    clearTimeout: (timer) => {
      once.delete(timer);
    },
    setInterval: (task, period) => {
      timers += 1;
      repeating.set(timers, { task, period });
      return timers;
    },
    clearInterval: (timer) => {
      repeating.delete(timer);
    },
    waits: () => [...once.values()].map(({ wait }) => wait),
    periods: () => [...repeating.values()].map(({ period }) => period),
    runOnce: () => {
      const due = [...once.values()];
      once.clear();
      due.forEach(({ task }) => {
        task();
      });
    },
    runRepeating: () => {
      repeating.forEach(({ task }) => {
        task();
      });
    },
  };
}

interface Page {
  readonly server: FakeCoreServer;
  readonly clock: ReturnType<typeof fakeClock>;
  readonly timers: FakeTimers;
  /** The root element of the document, which carries its language. */
  readonly page: { lang: string };
  /** The faults that the app recorded, oldest first. */
  readonly recorded: Fault[];
  readonly reload: () => void;
  readonly history: FakeHistory;
  readonly app: StartedApp;
}

let started: StartedApp | null = null;
let visible = true;

afterEach(() => {
  visible = true;
  started?.stop();
  started = null;
});

/** Start the app in a page of the browser, as main.tsx does. */
function start(
  prepare: (server: FakeCoreServer) => void = () => undefined,
  languages = ["en-GB"],
  accounts: readonly Account[] = [bookworm],
): Page {
  const server = fakeCoreServer(accounts, [fox]);
  prepare(server);
  const clock = fakeClock();
  const timers = fakeTimers();
  const page = { lang: "" };
  const root = document.body.appendChild(document.createElement("div"));
  const recorded: Fault[] = [];
  const reload = vi.fn<() => void>();
  const history = fakeHistory("/");
  const app = startApp({
    api: server,
    covers: fakeCovers,
        photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    events: window,
    timers,
    storage: fakeStorage(),
    history,
    languages,
    isVisible: () => visible,
    page,
    root,
    now: () => clock.now(),
    newId: fakeUuidSource(),
    recordFault: (fault) => recorded.push(fault),
    reload,
  });
  started = app;
  return { server, clock, timers, page, recorded, reload, history, app };
}

test("the app speaks the first supported language that the person prefers, and the document says which", async () => {
  const { page } = start(undefined, ["fr-FR", "nl-NL"]);

  expect(await heading("Inloggen")).toBeDefined();
  expect(page.lang).toBe("nl");
});

test("the form for a book starts in the language of the app", async () => {
  // SCREEN-014: an account without book languages uses the language of the app.
  const withoutLanguages = { ...bookworm, bookLanguages: [] };
  start(
    (server) => {
      server.holdSignIn(withoutLanguages);
    },
    ["nl-NL"],
    [withoutLanguages],
  );
  await heading("Boeken");

  follow("Een boek toevoegen");
  await heading("Zoek je boek");
  follow("Zelf invullen");
  await heading("Controleer je boek");

  expect(screen.getByLabelText<HTMLSelectElement>("Taal").value).toBe("nl");
});

test("the app follows the history of the browser when the browser moves back", async () => {
  const { history } = start((server) => {
    server.holdSignIn(bookworm);
  });
  await heading("Books");
  await openFindBook();

  history.go(-1);
  await history.moved();
  window.dispatchEvent(new PopStateEvent("popstate"));

  expect(await heading("Books")).toBeDefined();
});

test("the reading time follows the clock every second", async () => {
  const { clock, timers } = start((server) => {
    server.holdSignIn(bookworm);
  });
  await screen.findByRole("button", { name: "Start reading The Fox and the Crow" });
  press("Start reading The Fox and the Crow");
  await heading("You are reading");

  clock.advance(5_000);
  timers.runRepeating();

  await waitFor(() => {
    expect(screen.getByRole("timer", { name: "Reading time" }).textContent).toBe("0:05");
  });
  expect(timers.periods()).toEqual([1_000]);
});

test("a question that the core server leaves unanswered is asked again after its wait, and not once it is answered", async () => {
  const { server, timers } = start((down) => {
    down.goDown();
  });
  await waitFor(() => {
    expect(said().statuses).toEqual(["The app cannot reach its server. It keeps trying."]);
  });
  expect(timers.waits()).toEqual([1_000]);

  timers.runOnce();
  await settled();
  expect(timers.waits()).toEqual([2_000]);

  server.comeUp();
  window.dispatchEvent(new Event("online"));
  expect(await heading("Sign in")).toBeDefined();
  expect(timers.waits()).toEqual([]);
});

test("the app asks who is signed in when the network returns", async () => {
  const { server } = start((down) => {
    down.goDown();
  });
  await heading("Just a moment");
  server.comeUp();

  window.dispatchEvent(new Event("online"));

  expect(await heading("Sign in")).toBeDefined();
});

test("DEVICE-012 the app asks what changed when the person returns to it, and not when they leave", async () => {
  const { server } = start((down) => {
    down.goDown();
  });
  await heading("Just a moment");
  server.comeUp();

  visible = false;
  document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  await settled();
  expect(screen.queryByRole("heading", { name: "Sign in" })).toBeNull();

  visible = true;
  document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  expect(await heading("Sign in")).toBeDefined();
});

test("the app takes over the sign-in that another tab stored", async () => {
  const { server } = start();
  await heading("Sign in");
  server.holdSignIn(bookworm);

  window.dispatchEvent(new StorageEvent("storage", { key: "dogear.account" }));

  expect(await heading("Books")).toBeDefined();
});

test("a page that returns from the back/forward cache takes over the sign-in of the browser", async () => {
  const { server } = start();
  await heading("Sign in");
  server.holdSignIn(bookworm);

  window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));

  expect(await heading("Books")).toBeDefined();
});

test("a page that is shown for the first time asks nothing more", async () => {
  const { server, app } = start();
  await heading("Sign in");
  server.holdSignIn(bookworm);

  window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false }));
  await settled();

  expect(app.logic.signIn.state.value).toEqual({ kind: "signedOut" });
});

test("an app that is stopped leaves the page and follows the browser no more", async () => {
  const { server, timers, page, app } = start();
  await heading("Sign in");
  server.holdSignIn(bookworm);

  app.stop();
  window.dispatchEvent(new Event("online"));
  await settled();

  expect(screen.queryByRole("main")).toBeNull();
  expect(app.logic.signIn.state.value).toEqual({ kind: "signedOut" });
  expect(timers.periods()).toEqual([]);
  locale.value = "nl";
  expect(page.lang).toBe("en");
});

test("a document without the element for the app is refused", () => {
  expect(() =>
    startApp({
      api: fakeCoreServer([bookworm]),
      covers: fakeCovers,
        photos: fakePhotoScaler(),
      photoStore: fakePhotoStore(),
      coverStore: fakeCoverStore(),
      events: window,
      timers: fakeTimers(),
      storage: fakeStorage(),
      history: fakeHistory("/"),
      languages: [],
      isVisible: () => visible,
      page: { lang: "" },
      root: null,
      now: () => 0,
      newId: fakeUuidSource(),
      recordFault: () => undefined,
      reload: () => undefined,
    }),
  ).toThrow("no element");
});

const uncaught = { kind: "uncaught", error: "TypeError" };

test.each([
  ["an error that no code handles", () => new ErrorEvent("error", { error: new TypeError("Bookworm") })],
  [
    "a promise that is rejected and that no code handles",
    () => Object.assign(new Event("unhandledrejection"), { reason: new TypeError("Bookworm") }),
  ],
])("FAULT-001 %s is recorded and told, with the way to reload", async (_name, event) => {
  const { recorded, reload } = start();
  await heading("Sign in");

  window.dispatchEvent(event());

  await waitFor(() => {
    expect(said().alerts).toEqual(["Something went wrong in the app."]);
  });
  expect(recorded).toEqual([expect.objectContaining(uncaught)]);
  press("Reload the page");
  expect(reload).toHaveBeenCalledOnce();
  expect(takeFaults()).toEqual([expect.objectContaining(uncaught)]);
});

test("FAULT-001 a fault that a module reports is recorded once", async () => {
  const { recorded } = start();
  await heading("Sign in");
  const fault: Fault = { kind: "outsideContract", operation: "listBooks", status: 200 };

  reportFault(fault);
  reportFault({ kind: "unreadableStoredValue", value: "account" });
  reportFault(fault);

  expect(recorded).toEqual([fault, { kind: "unreadableStoredValue", value: "account" }]);
  expect(takeFaults()).toHaveLength(2);
});

test("FAULT-001 a storage that refuses is told without the way to reload", async () => {
  start();
  await heading("Sign in");

  reportFault({ kind: "storageRefused", action: "write", error: "QuotaExceededError" });
  reportFault({ kind: "uncaught", error: "TypeError", frames: [] });

  // One live region tells every fault.
  const told = [
    "Something went wrong in the app.",
    "This device cannot save what you do right now. Keep this page open.",
  ];
  await waitFor(() => {
    expect(said().alerts).toEqual([told.join("")]);
  });
  // A reload would lose what the storage did not take.
  expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
  takeFaults();
});

test("FAULT-001 an app that is stopped records no fault", async () => {
  const { recorded, app } = start();
  await heading("Sign in");

  app.stop();
  window.dispatchEvent(new ErrorEvent("error", { error: new TypeError("Bookworm") }));
  reportFault({ kind: "unreadableStoredValue", value: "account" });

  expect(recorded).toEqual([]);
  expect(takeFaults()).toEqual([{ kind: "unreadableStoredValue", value: "account" }]);
});
