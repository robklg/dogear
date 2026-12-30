import type { DeviceReadingSession, HeldSession } from "./device-record";
import type { Route } from "./navigation";
import type { SignInState } from "./sign-in";

/** The screens of the browser app. It shows one at a time. */
export type Screen =
  "checkingSignIn" | "signIn" | "onboarding" | "reading" | "scan" | "nameWords" | "summary" | "submitted" | Route;

/** The screens of a reading session that is not left. No link leads away from one. */
export const sessionScreens: readonly Screen[] = ["reading", "scan", "nameWords", "summary", "submitted"];

function sessionScreen(session: DeviceReadingSession): "reading" | "scan" | "nameWords" | "summary" | "submitted" | null {
  switch (session.kind) {
    case "none":
      return null;
    case "reading":
    case "paused":
      return "reading";
    case "awaitingSummary":
      if (!session.scanned) {
        return "scan";
      }
      // After the photos and before the hand-in, where the reading session asks for words (SCREEN-072).
      return session.asksWords === true && session.wordsDone !== true ? "nameWords" : "summary";
    case "submitted":
      return session.left ? null : "submitted";
  }
}

/**
 * The screen for the sign-in and the reading session on the device. The
 * account that signed in last on the device sees its screens before the core
 * server has confirmed the sign-in, so an outage hides none of them. The app
 * sends nothing meanwhile. A submitted reading session whose screen the reader
 * left shows no screen. Without a reading session, `route` is the screen that
 * the reader chose. An open onboarding stands in its place, apart from the
 * account and the household screen.
 */
export function screenFor(
  signIn: SignInState,
  session: DeviceReadingSession,
  route: Route,
  isOnboarding = false,
): Screen {
  if (signIn.kind === "signedOut") {
    return "signIn";
  }
  const isFirstVisit = signIn.kind === "unknown" && signIn.lastAccount === null;
  const ofSession = sessionScreen(session);
  // The questions of a submitted reading session and the celebration of its book open over its screen,
  // so the way back leads there.
  if (ofSession === "submitted" && (route === "questions" || route === "celebration")) {
    return route;
  }
  const chosen = isOnboarding && route !== "account" && route !== "household" ? "onboarding" : route;
  return ofSession ?? (isFirstVisit ? "checkingSignIn" : chosen);
}

/** Whether the device holds a submitted summary whose reading session the core server has not refused for good. */
export function summaryIsSaved(session: DeviceReadingSession, held: readonly HeldSession[]): boolean {
  return (
    session.kind === "submitted" && !held.some(({ id, refusal }) => id === session.id && refusal?.final === true)
  );
}

export function draftOf(session: DeviceReadingSession): string {
  return session.kind === "awaitingSummary" || session.kind === "submitted" ? (session.draft ?? "") : "";
}

export function summaryOf(session: DeviceReadingSession): string {
  return session.kind === "submitted" ? session.summary : "";
}

export function bookIdOf(session: DeviceReadingSession): string | null {
  return session.kind === "none" ? null : session.bookId;
}
