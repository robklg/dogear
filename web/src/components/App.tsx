import type { JSX } from "preact";

import type { Logic, Screen, SignOut } from "../logic";
import { fill, messages } from "../messages";
import { BooksScreen } from "./BooksScreen";
import { CheckingScreen } from "./CheckingScreen";
import { Alert } from "./Feedback";
import { Notices } from "./Notices";
import { ReadingScreen } from "./ReadingScreen";
import { SignInScreen } from "./SignInScreen";
import { SubmittedScreen } from "./SubmittedScreen";
import { SummaryScreen } from "./SummaryScreen";

// One component per screen, so a screen that appears is new on the page and
// takes the focus.
const screens: Readonly<Record<Screen, (props: { readonly logic: Logic }) => JSX.Element>> = {
  checkingSignIn: CheckingScreen,
  signIn: SignInScreen,
  books: BooksScreen,
  reading: ReadingScreen,
  summary: SummaryScreen,
  submitted: SubmittedScreen,
};

function AccountBar({ name, signOut }: { readonly name: string; readonly signOut: SignOut }): JSX.Element {
  const text = messages.value;
  return (
    <div class="account">
      <p>{fill(text.greeting, { name })}</p>
      <button type="button" onClick={() => void signOut.signOut()}>
        {text.signOutAction}
      </button>
      <Alert message={signOut.failure.value} />
    </div>
  );
}

export function App({ logic }: { readonly logic: Logic }): JSX.Element {
  const CurrentScreen = screens[logic.view.screen.value];
  const name = logic.signOut.accountName.value;
  return (
    <>
      <header>
        <p class="app-name">{messages.value.appName}</p>
        {name === null ? null : <AccountBar name={name} signOut={logic.signOut} />}
      </header>
      <Notices logic={logic} />
      <CurrentScreen logic={logic} />
    </>
  );
}
