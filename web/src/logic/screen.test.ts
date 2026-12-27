import { expect, test } from "vitest";

import type { DeviceReadingSession, HeldSession } from "./device-record";
import type { Account } from "./ports";
import { bookIdOf, draftOf, screenFor, summaryIsSaved, summaryOf } from "./screen";
import type { SignInState } from "./sign-in";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [], tier: "navigator", goals: ["comprehension"] };
const started = {
  id: "00000000-0000-4000-8000-000000000001",
  bookId: "00000000-0000-4000-8000-00000000000b",
  startedAt: "2026-03-14T16:00:00.000Z",
};
const stopped = { ...started, stoppedAt: "2026-03-14T16:20:00.000Z" };

const none: DeviceReadingSession = { kind: "none" };
const reading: DeviceReadingSession = { kind: "reading", ...started };
const awaitingSummary: DeviceReadingSession = { kind: "awaitingSummary", ...stopped, draft: "A fox", scanned: true };
const stoppedNow: DeviceReadingSession = { ...awaitingSummary, scanned: false };
const submitted: DeviceReadingSession = { kind: "submitted", ...stopped, summary: "A fox outwits a crow.", left: false };
const left: DeviceReadingSession = { ...submitted, left: true };

const signedIn: SignInState = { kind: "signedIn", account: bookworm };
const signedOut: SignInState = { kind: "signedOut" };
const firstVisit: SignInState = { kind: "unknown", lastAccount: null };
const unconfirmed: SignInState = { kind: "unknown", lastAccount: bookworm };

test.each([
  ["the check of the sign-in on a first visit", firstVisit, none, "checkingSignIn"],
  ["the sign-in form when no account is signed in", signedOut, none, "signIn"],
  ["the sign-in form whatever the device holds", signedOut, reading, "signIn"],
  ["the books when the reader has no reading session", signedIn, none, "books"],
  ["the reading while the reader reads", signedIn, reading, "reading"],
  ["the photos of the pages after the reader stopped", signedIn, stoppedNow, "scan"],
  ["the summary after the photos of the pages", signedIn, awaitingSummary, "summary"],
  ["the submitted summary after the reader submitted it", signedIn, submitted, "submitted"],
  ["the books after the reader left the submitted summary", signedIn, left, "books"],
  ["the running reading session before the sign-in is confirmed", unconfirmed, reading, "reading"],
  ["the summary draft before the sign-in is confirmed", unconfirmed, awaitingSummary, "summary"],
  ["the submitted summary before the sign-in is confirmed", unconfirmed, submitted, "submitted"],
] as const)("the app shows %s", (_name, signIn, session, screen) => {
  expect(screenFor(signIn, session, "books")).toBe(screen);
});

test.each([
  ["without a reading session", none],
  ["after the reader left the submitted summary", left],
] as const)("SCREEN-028 before the sign-in is confirmed the last account sees its books %s", (_name, session) => {
  expect(screenFor(unconfirmed, session, "books")).toBe("books");
});

test.each(["findBook", "checkBook", "account", "household"] as const)(
  "the app shows the screen %s that the reader chose, when the reader has no reading session",
  (route) => {
    expect(screenFor(signedIn, none, route)).toBe(route);
    expect(screenFor(unconfirmed, none, route)).toBe(route);
  },
);

test.each([
  ["the sign-in form", signedOut, none, "signIn"],
  ["the reading", signedIn, reading, "reading"],
  ["the summary", signedIn, awaitingSummary, "summary"],
  ["the check of the sign-in", firstVisit, none, "checkingSignIn"],
] as const)("the app shows %s whatever screen the reader chose", (_name, signIn, session, screen) => {
  expect(screenFor(signIn, session, "account")).toBe(screen);
});

test.each(["books", "book", "questions", "findBook", "checkBook"] as const)(
  "SCREEN-049 the onboarding stands in place of the screen %s",
  (route) => {
    expect(screenFor(signedIn, none, route, true)).toBe("onboarding");
  },
);

test.each(["account", "household"] as const)("SCREEN-049 the screen %s opens during the onboarding", (route) => {
  expect(screenFor(signedIn, none, route, true)).toBe(route);
});

test.each([
  ["a running reading session", reading, "reading"],
  ["the photos of the pages", stoppedNow, "scan"],
  ["a summary that is written", awaitingSummary, "summary"],
  ["a submitted reading session", submitted, "submitted"],
  ["no reading session that the reader left", left, "onboarding"],
] as const)("SCREEN-052 %s comes before the onboarding", (_name, session, screen) => {
  expect(screenFor(signedIn, session, "books", true)).toBe(screen);
});

test.each(["questions", "celebration"] as const)(
  "SCREEN-037 SCREEN-090 the screen %s opens over a submitted reading session and over no other",
  (route) => {
    expect(screenFor(signedIn, submitted, route)).toBe(route);
    expect(screenFor(signedIn, reading, route)).toBe("reading");
    expect(screenFor(signedIn, awaitingSummary, route)).toBe("summary");
  },
);

test("SCREEN-049 there is no onboarding when signed out, or before the first sign-in is known", () => {
  expect(screenFor(signedOut, none, "books", true)).toBe("signIn");
  expect(screenFor(firstVisit, none, "books", true)).toBe("checkingSignIn");
});

test("the draft, the summary and the book come from the reading session on the device", () => {
  expect([draftOf(awaitingSummary), draftOf(reading)]).toEqual(["A fox", ""]);
  expect([summaryOf(submitted), summaryOf(awaitingSummary)]).toEqual(["A fox outwits a crow.", ""]);
  expect([bookIdOf(reading), bookIdOf(none)]).toEqual([started.bookId, null]);
});

const held: HeldSession = {
  ...stopped,
  draft: "",
  scanned: true,
  summary: { text: "A fox outwits a crow.", writtenAt: "2026-03-14T16:25:00.000Z" },
  left: false,
  setAside: false,
  confirmed: "none",
  stopPassed: false,
  refusal: null,
};
const refusal = { step: "start", code: "reading_session_conflict", final: true, dismissed: true } as const;

test("a submitted summary counts as saved while the core server has not refused its reading session for good", () => {
  const waiting = { ...held, refusal: { ...refusal, final: false } };
  const other = { ...held, id: "00000000-0000-4000-8000-000000000009", refusal };

  expect(summaryIsSaved(submitted, [held])).toBe(true);
  expect(summaryIsSaved(submitted, [waiting, other])).toBe(true);
});

test("a submitted summary of a reading session that the core server refused does not count as saved", () => {
  expect(summaryIsSaved(submitted, [{ ...held, refusal }])).toBe(false);
});

test("without a submitted summary there is none that is saved", () => {
  expect(summaryIsSaved(awaitingSummary, [])).toBe(false);
});
