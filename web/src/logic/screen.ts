import type { DeviceReadingSession, HeldSession } from "./device-record";
import type { Route } from "./navigation";
import type { SignInState } from "./sign-in";

/** The screens of the browser app. It shows one at a time. */
export type Screen = "checkingSignIn" | "signIn" | "reading" | "scan" | "summary" | "submitted" | Route;

function sessionScreen(session: DeviceReadingSession): "reading" | "scan" | "summary" | "submitted" | null {
  switch (session.kind) {
    case "none":
      return null;
    case "reading":
      return "reading";
    case "awaitingSummary":
      return session.scanned ? "summary" : "scan";
    case "submitted":
      return session.left ? null : "submitted";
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
 * the sign-in, so an outage does not hide it. A submitted reading session
 * whose screen the reader left shows no screen. `confirmedAccountId` names the account whose sign-in the core server confirmed last in this page.
 * Without a reading session, `route` is the screen that the reader chose.
 */
export function screenFor(
  signIn: SignInState,
  session: DeviceReadingSession,
  confirmedAccountId: string | null,
  route: Route,
): Screen {
  if (signIn.kind === "signedOut") {
    return "signIn";
  }
  const withoutReadingSession = isAccountOfPage(signIn, confirmedAccountId) ? route : "checkingSignIn";
  return sessionScreen(session) ?? withoutReadingSession;
}

/** Whether the device holds a submitted summary whose reading session the core server has not refused for good. */
export function summaryIsSaved(session: DeviceReadingSession, held: readonly HeldSession[]): boolean {
  return (
    session.kind === "submitted" && !held.some(({ id, refusal }) => id === session.id && refusal?.final === true)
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
