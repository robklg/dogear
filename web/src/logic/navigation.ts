import { signal, type ReadonlySignal } from "@preact/signals";

import type { BrowserHistory } from "./ports";

/** The screens that a person chooses. Each has a path, and Back goes to its parent. */
export type Route =
  | "books"
  | "book"
  | "questions"
  | "celebration"
  | "findBook"
  | "checkBook"
  | "account"
  | "household"
  | "householdReader"
  | "readerSettings"
  | "readerGraphs"
  | "readerBooks"
  | "readerBook"
  | "readerSession"
  | "readerBookSession"
  | "themes"
  | "statistics"
  | "collection"
  | "challenge";

const table: Readonly<Record<Route, { readonly path: string; readonly parent: Route | null }>> = {
  books: { path: "/", parent: null },
  book: { path: "/books/current", parent: "books" },
  questions: { path: "/books/current/questions", parent: "book" },
  celebration: { path: "/books/current/finished", parent: "book" },
  findBook: { path: "/books/find", parent: "books" },
  checkBook: { path: "/books/new", parent: "findBook" },
  account: { path: "/account", parent: "books" },
  household: { path: "/household", parent: "books" },
  householdReader: { path: "/household/reader", parent: "household" },
  readerSettings: { path: "/household/reader/settings", parent: "householdReader" },
  readerGraphs: { path: "/household/reader/graphs", parent: "householdReader" },
  readerBooks: { path: "/household/reader/books", parent: "householdReader" },
  readerBook: { path: "/household/reader/book", parent: "readerBooks" },
  // One screen with two paths, so that the table tells where the parent came from.
  readerSession: { path: "/household/reader/session", parent: "householdReader" },
  readerBookSession: { path: "/household/reader/book/session", parent: "readerBook" },
  themes: { path: "/themes", parent: "account" },
  statistics: { path: "/statistics", parent: "books" },
  collection: { path: "/words", parent: "books" },
  challenge: { path: "/challenge", parent: "books" },
};

const routes = Object.keys(table) as Route[];

function routeOfPath(path: string): Route | null {
  return routes.find((route) => table[route].path === path) ?? null;
}

/** The route and the routes before it, the first one first. */
function lineOf(route: Route): Route[] {
  const parent = table[route].parent;
  return parent === null ? [route] : [...lineOf(parent), route];
}

// The functions are properties, so a component can pass one on as a handler.
export interface Navigation {
  /** The screen that the current entry of the history names. */
  readonly route: ReadonlySignal<Route>;
  readonly pathOf: (route: Route) => string;
  /** Show a screen as a new entry of the history. */
  readonly open: (route: Route) => void;
  /** Go to the screen before this one. */
  readonly back: () => void;
  /** Go to a screen that stands before this one, in one move. */
  readonly backTo: (route: Route) => void;
  /** Go to the first screen of the app, as many entries back as it is deep. */
  readonly home: () => void;
  /** Read the entry that the browser moved to. */
  readonly follow: () => void;
}

/**
 * The screens that a person chose, and the history of the browser that holds
 * them. A page that the app did not write starts a history of its own: the
 * screens before it are written first, so Back never leaves the app.
 */
export function createNavigation(history: BrowserHistory): Navigation {
  const route = signal<Route>("books");
  let depth = 0;

  function read(): void {
    const { path, depth: written } = history.entry();
    // The depth first: whoever watches the route runs at once, and may move from there.
    depth = written ?? 0;
    route.value = routeOfPath(path) ?? "books";
  }

  function start(): void {
    const { path, depth: written } = history.entry();
    if (written === null || routeOfPath(path) === null) {
      const line = lineOf(routeOfPath(path) ?? "books");
      history.replace(table[line[0] ?? "books"].path, 0);
      line.slice(1).forEach((screen, place) => {
        history.push(table[screen].path, place + 1);
      });
    }
    read();
  }

  start();

  return {
    route,
    pathOf: (screen) => table[screen].path,
    open: (screen) => {
      if (screen === route.value) {
        return;
      }
      depth += 1;
      history.push(table[screen].path, depth);
      route.value = screen;
    },
    back: () => {
      const parent = table[route.value].parent;
      if (depth > 0) {
        history.go(-1);
      } else if (parent !== null) {
        history.replace(table[parent].path, 0);
        read();
      }
    },
    backTo: (target) => {
      const steps = lineOf(route.value).length - lineOf(target).length;
      if (depth >= steps) {
        history.go(-steps);
      } else {
        history.replace(table[target].path, depth);
        read();
      }
    },
    home: () => {
      if (depth > 0) {
        history.go(-depth);
      }
    },
    follow: read,
  };
}
