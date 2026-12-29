import { fireEvent, screen, waitFor } from "@testing-library/preact";
import { afterEach, expect, test, vi } from "vitest";

import { reportFault, takeFaults, type Account, type Fault, type Theme } from "./logic";
import { locale } from "./messages";
import { knownLanguage } from "./mock/language";
import { startApp, type BrowserTimers, type StartedApp } from "./start";
import { bookworm, follow, fox, heading, openFindBook, press, said, startReading } from "./test/app";
import { fakeClock, fakeCoreServer, fakeCoverPixels, PASSWORD,fakeCoverStore, fakeCovers, fakePhotoScaler, fakePhotoStore, fakeHistory, fakeStorage, fakeUuidSource, settled, type FakeCoreServer, type FakeHistory } from "./test/fakes";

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
  /** The themes that the app showed the page in, oldest first. Null is that of the device. */
  readonly themes: (Theme | null)[];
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
  storage = fakeStorage(),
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
  const themes: (Theme | null)[] = [];
  const app = startApp({
    api: server,
    covers: fakeCovers,
        photos: fakePhotoScaler(),
    photoStore: fakePhotoStore(),
    coverStore: fakeCoverStore(),
    coverPixels: fakeCoverPixels(),
    events: window,
    timers,
    storage,
    history,
    languages,
    isVisible: () => visible,
    page,
    showTheme: (theme) => themes.push(theme),
    root,
    now: () => clock.now(),
    newId: fakeUuidSource(),
    recordFault: (fault) => recorded.push(fault),
    reload,
  });
  started = app;
  return { server, clock, timers, page, themes, recorded, reload, history, app };
}

test("the app speaks the first supported language that the person prefers, and the document says which", async () => {
  const { page } = start(undefined, ["fr-FR", "nl-NL"]);

  expect(await heading("Inloggen")).toBeDefined();
  expect(page.lang).toBe("nl");
});

const dutchBookworm: Account = { ...bookworm, appLanguage: knownLanguage("nl") };

/** A device on which this account signed in last. */
function storageOf(account: Account): ReturnType<typeof fakeStorage> {
  const storage = fakeStorage();
  storage.setItem("dogear.account", JSON.stringify(account));
  return storage;
}

test("SCREEN-033 a signed-in account sees the app in its own language, not that of the browser", async () => {
  const { page } = start(
    (server) => {
      server.holdSignIn(dutchBookworm);
    },
    ["en-GB"],
    [dutchBookworm],
  );

  expect(await heading("Boeken")).toBeDefined();
  expect(page.lang).toBe("nl");
});

test("SCREEN-033 the last account on the device is shown in its language from the first render", () => {
  const { page } = start(
    (server) => {
      server.goDown();
    },
    ["en-GB"],
    [dutchBookworm],
    storageOf(dutchBookworm),
  );

  expect(screen.getByRole("heading", { level: 1, name: "Boeken" })).toBeDefined();
  expect(page.lang).toBe("nl");
});

test.each<[string, Account]>([
  ["an account that an earlier version stored", bookworm],
  ["a language that the app has no text for", { ...bookworm, appLanguage: knownLanguage("fr") }],
])("SCREEN-033 with %s the app follows the browser", (_case, account) => {
  const { page } = start(
    (server) => {
      server.goDown();
    },
    ["nl-NL"],
    [account],
    storageOf(account),
  );

  expect(page.lang).toBe("nl");
});

test("SCREEN-033 the sign-in screen follows the browser, and the next account its own language", async () => {
  const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "Storyteller" };
  const { app, page } = start(
    (server) => {
      server.holdSignIn(dutchBookworm);
    },
    ["en-GB"],
    [dutchBookworm, storyteller],
  );
  await heading("Boeken");

  await app.logic.signOut.signOut();
  expect(await heading("Sign in")).toBeDefined();
  expect(page.lang).toBe("en");

  await app.logic.signIn.signIn({ name: "Storyteller", password: PASSWORD });
  expect(await heading("Books")).toBeDefined();
});

test("SCREEN-033 a language that a parent set arrives when the reader returns to the app", async () => {
  const { server, page } = start((down) => {
    down.holdSignIn(bookworm);
  });
  await heading("Books");

  server.holdSignIn(dutchBookworm);
  await server.setAppLanguage(dutchBookworm.id, knownLanguage("nl"));
  document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));

  expect(await heading("Boeken")).toBeDefined();
  expect(page.lang).toBe("nl");
});

test("SCREEN-033 the app takes over the language of the account that another tab stored", async () => {
  const storage = fakeStorage();
  const { server } = start(undefined, ["en-GB"], [dutchBookworm], storage);
  await heading("Sign in");
  server.holdSignIn(dutchBookworm);
  storage.setItem("dogear.account", JSON.stringify(dutchBookworm));

  window.dispatchEvent(new StorageEvent("storage", { key: "dogear.account" }));

  expect(await heading("Boeken")).toBeDefined();
});

const darkBookworm: Account = { ...bookworm, theme: "dark" };

test("SCREEN-054 the last account on the device is shown in its theme from the first render", () => {
  const { themes } = start(
    (server) => {
      server.goDown();
    },
    ["en-GB"],
    [darkBookworm],
    storageOf(darkBookworm),
  );

  expect(themes).toEqual(["dark"]);
});

test("SCREEN-054 a chosen theme shows at once, a sign-out returns to the device and the next account has its own", async () => {
  const storyteller: Account = { ...bookworm, id: "00000000-0000-4000-8000-00000000000c", name: "Storyteller", theme: "light" };
  const { app, themes } = start(
    (server) => {
      server.holdSignIn(bookworm);
    },
    ["en-GB"],
    [bookworm, storyteller],
  );
  await heading("Books");
  expect(themes.at(-1)).toBeNull();

  await app.logic.settings.theme.choose("dark");
  expect(themes.at(-1)).toBe("dark");

  await app.logic.signOut.signOut();
  await heading("Sign in");
  expect(themes.at(-1)).toBeNull();

  await app.logic.signIn.signIn({ name: "Storyteller", password: PASSWORD });
  await heading("Books");
  expect(themes.at(-1)).toBe("light");
});

test("SCREEN-054 the app takes over the theme of the account that another tab stored", async () => {
  const storage = fakeStorage();
  const { server, themes } = start(undefined, ["en-GB"], [darkBookworm], storage);
  await heading("Sign in");
  server.holdSignIn(darkBookworm);
  storage.setItem("dogear.account", JSON.stringify(darkBookworm));

  window.dispatchEvent(new StorageEvent("storage", { key: "dogear.account" }));

  await heading("Books");
  expect(themes.at(-1)).toBe("dark");
});

const storytellerParent: Account = {
  ...bookworm,
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Storyteller",
  role: "parent",
};

function chooseLanguage(select: HTMLElement, value: string): void {
  fireEvent.change(select, { target: { value } });
}

/** The app on the account screen of the one who is signed in. */
async function onAccountScreen(account: Account = bookworm, accounts: readonly Account[] = [account]): Promise<Page> {
  const made = start(
    (server) => {
      server.holdSignIn(account);
    },
    ["en-GB"],
    accounts,
  );
  await heading("Books");
  made.app.logic.navigation.open("account");
  await heading("Your account");
  return made;
}

test("SCREEN-034 the account screen offers the device and each language in its own name", async () => {
  await onAccountScreen();

  const select = screen.getByLabelText<HTMLSelectElement>("Language of the app");

  expect([...select.options].map((option) => [option.value, option.text])).toEqual([
    ["", "Same as this device"],
    ["en", "English"],
    ["nl", "Nederlands"],
  ]);
  expect(select.value).toBe("");
});

test("SCREEN-034 a choice changes the text at once, and the device can be chosen again", async () => {
  const { page } = await onAccountScreen();

  chooseLanguage(screen.getByLabelText("Language of the app"), "nl");

  expect(await heading("Je account")).toBeDefined();
  expect(page.lang).toBe("nl");
  expect(screen.getByLabelText<HTMLSelectElement>("Taal van de app").value).toBe("nl");
  chooseLanguage(screen.getByLabelText("Taal van de app"), "");
  expect(await heading("Your account")).toBeDefined();
});

test("SCREEN-034 a choice that is not stored keeps the earlier one, also a second time", async () => {
  const { server } = await onAccountScreen();
  server.goDown();
  const select = screen.getByLabelText<HTMLSelectElement>("Language of the app");

  const keptAndTold = async (): Promise<void> => {
    chooseLanguage(select, "nl");
    await waitFor(() => {
      expect(select.value).toBe("");
    });
    expect(said().alerts).toEqual(["The app cannot reach its server. Wait a moment and try again."]);
  };
  await keptAndTold();
  await keptAndTold();
});

test("SCREEN-034 a parent chooses the language of a reader, and their own stays", async () => {
  const { server, page, app } = await onAccountScreen(storytellerParent, [storytellerParent, bookworm]);
  app.logic.navigation.open("household");
  await heading("The household");
  fireEvent.click(await screen.findByRole("link", { name: "Bookworm Reader" }));
  await heading("Bookworm");
  fireEvent.click(screen.getByRole("link", { name: "View or edit settings" }));
  await heading("Settings of Bookworm");
  fireEvent.click(screen.getByRole("button", { name: "Edit" }));

  chooseLanguage(screen.getByLabelText("Language of the app"), "nl");
  await settled();

  expect(page.lang).toBe("en");
  const listed = await server.listAccounts();
  expect(listed.kind === "confirmed" ? listed.data.map((account) => account.appLanguage) : null).toEqual([
    "nl",
    undefined,
  ]);
});

test("SCREEN-034 a parent chooses their own language on the account screen and sees it at once", async () => {
  await onAccountScreen(storytellerParent);

  chooseLanguage(screen.getByLabelText("Language of the app"), "nl");

  expect(await heading("Je account")).toBeDefined();
});

test("SCREEN-014 without book languages the add-book form follows a change of the app language", async () => {
  const withoutLanguages = { ...bookworm, bookLanguages: [] };
  const { app } = await onAccountScreen(withoutLanguages);
  const { language } = app.logic.books.form;
  expect(language.value).toBe("en");

  await app.logic.appLanguageEditor.choose("nl");

  expect(language.value).toBe("nl");
});

test.each<[string, (app: StartedApp) => void]>([
  ["a running reading session", () => undefined],
  [
    "a summary that is being written",
    (app) => {
      app.logic.reading.stop();
      app.logic.reading.changeDraft("A fox outwits a crow.");
    },
  ],
])("%s survives a change of the app language", async (_case, goOn) => {
  const { app } = start((server) => {
    server.holdSignIn(bookworm);
  });
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  app.logic.reading.start(fox.id);
  goOn(app);
  const before = app.logic.reading.session.value;

  await app.logic.appLanguageEditor.choose("nl");

  expect(app.logic.reading.session.value).toEqual(before);
});

test("SCREEN-034 a reader is offered their own app language only", async () => {
  await onAccountScreen(bookworm, [bookworm, storytellerParent]);

  expect(screen.getAllByLabelText("Language of the app")).toHaveLength(1);
  expect(screen.queryByRole("link", { name: "The household" })).toBeNull();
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
  await screen.findByRole("button", { name: "Open The Fox and the Crow" });
  await startReading();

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
      coverPixels: fakeCoverPixels(),
      events: window,
      timers: fakeTimers(),
      storage: fakeStorage(),
      history: fakeHistory("/"),
      languages: [],
      isVisible: () => visible,
      page: { lang: "" },
      showTheme: () => undefined,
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
