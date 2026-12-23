import { expect, test } from "vitest";

import type { DeviceReadingSession, HeldSession } from "./device-record";
import type { Account } from "./ports";
import { bookIdOf, draftOf, screenFor, summaryIsSaved, summaryOf } from "./screen";
import type { SignInState } from "./sign-in";

const bookworm: Account = { id: "00000000-0000-4000-8000-00000000000a", name: "bookworm", role: "reader", bookLanguages: [] };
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
  ["the running reading session before the sign-in is confirmed", unconfirmed, reading, "reading"],
  ["the summary draft before the sign-in is confirmed", unconfirmed, awaitingSummary, "summary"],
  ["the submitted summary before the sign-in is confirmed", unconfirmed, submitted, "submitted"],
  ["the check of the sign-in when the device holds no reading session", unconfirmed, none, "checkingSignIn"],
] as const)("the app shows %s", (_name, signIn, session, screen) => {
  expect(screenFor(signIn, session, null, "books")).toBe(screen);
});

test.each([
  ["the books", none, "books"],
  ["the running reading session", reading, "reading"],
] as const)(
  "the app goes on showing %s while the core server confirms the same account once more",
  (_name, session, screen) => {
    expect(screenFor(unconfirmed, session, bookworm.id, "books")).toBe(screen);
  },
);

test.each(["findBook", "checkBook", "account"] as const)(
  "the app shows the screen %s that the reader chose, when the reader has no reading session",
  (route) => {
    expect(screenFor(signedIn, none, bookworm.id, route)).toBe(route);
  },
);

test.each([
  ["the sign-in form", signedOut, none, "signIn"],
  ["the reading", signedIn, reading, "reading"],
  ["the summary", signedIn, awaitingSummary, "summary"],
  ["the check of the sign-in", firstVisit, none, "checkingSignIn"],
] as const)("the app shows %s whatever screen the reader chose", (_name, signIn, session, screen) => {
  expect(screenFor(signIn, session, null, "account")).toBe(screen);
});

test("the app checks the sign-in when the device holds another account than the one that was confirmed", () => {
  expect(screenFor(unconfirmed, none, "00000000-0000-4000-8000-00000000000c", "books")).toBe("checkingSignIn");
});

test("the app shows the books after the reader left the submitted summary", () => {
  expect(screenFor(signedIn, left, bookworm.id, "books")).toBe("books");
});

test("the app checks the sign-in after the reader left the submitted summary without a confirmed sign-in", () => {
  expect(screenFor(unconfirmed, left, null, "books")).toBe("checkingSignIn");
});

test("the app shows the submitted summary that the reader has not left", () => {
  expect(screenFor(signedIn, submitted, bookworm.id, "books")).toBe("submitted");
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
