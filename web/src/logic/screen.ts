import type { DeviceReadingSession, Rejection } from "./device-record";
import type { Route } from "./navigation";
import type { SignInState } from "./sign-in";

/** The screens of the browser app. It shows one at a time. */
export type Screen = "checkingSignIn" | "signIn" | "reading" | "summary" | "submitted" | Route;

function sessionScreen(
  session: DeviceReadingSession,
  leftReadingSessionId: string | null,
): "reading" | "summary" | "submitted" | null {
  switch (session.kind) {
    case "none":
      return null;
    case "reading":
      return "reading";
    case "awaitingSummary":
      return "summary";
    case "submitted":
      return session.id === leftReadingSessionId ? null : "submitted";
  }
}

// While the core server confirms once more the account that it confirmed
// before, the reader goes on where they were. The app sends nothing meanwhile.
function isAccountOfPage(
  signIn: Exclude<SignInState, { readonly kind: "signedOut" }>,
  confirmedAccountId: string | null,
): boolean {
  if (signIn.kind === "signedIn") {
    return true;
  }
  return confirmedAccountId !== null && signIn.lastAccount?.id === confirmedAccountId;
}

/**
 * The screen for the sign-in and the reading session on the device. A reading
 * session that the device holds is shown before the core server has confirmed
 * the sign-in, so an outage does not hide it. `leftReadingSessionId` names the
 * submitted reading session whose screen the reader left. `confirmedAccountId`
 * names the account whose sign-in the core server confirmed last in this page.
 * Without a reading session, `route` is the screen that the reader chose.
 */
export function screenFor(
  signIn: SignInState,
  session: DeviceReadingSession,
  leftReadingSessionId: string | null,
  confirmedAccountId: string | null,
  route: Route,
): Screen {
  if (signIn.kind === "signedOut") {
    return "signIn";
  }
  const withoutReadingSession = isAccountOfPage(signIn, confirmedAccountId) ? route : "checkingSignIn";
  return sessionScreen(session, leftReadingSessionId) ?? withoutReadingSession;
}

/** Whether the device holds a submitted summary that the core server has not rejected. */
export function summaryIsSaved(session: DeviceReadingSession, rejections: readonly Rejection[]): boolean {
  return (
    session.kind === "submitted" &&
    !rejections.some(({ write }) => write.kind === "summary" && write.readingSessionId === session.id)
  );
}

export function draftOf(session: DeviceReadingSession): string {
  return session.kind === "awaitingSummary" ? session.draft : "";
}

export function summaryOf(session: DeviceReadingSession): string {
  return session.kind === "submitted" ? session.summary : "";
}

export function bookIdOf(session: DeviceReadingSession): string | null {
  return session.kind === "none" ? null : session.bookId;
}
