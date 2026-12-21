import type { JSX } from "preact";

import type { Logic, Screen, SignOut } from "../logic";
import { fill, messages } from "../messages";
import { BooksScreen } from "./BooksScreen";
import { CheckingScreen } from "./CheckingScreen";
import { Notices } from "./Notices";
import { ReadingScreen } from "./ReadingScreen";
import { SignInScreen } from "./SignInScreen";
import { SubmittedScreen } from "./SubmittedScreen";
import { SummaryScreen } from "./SummaryScreen";
import { Button } from "./ui/Button";
import { Mark } from "./ui/Mark";
import { Alert } from "./ui/Notice";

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

// A reader who reads is asked for nothing, so the app bar waits.
function isReading(logic: Logic): boolean {
  return logic.view.screen.value === "reading";
}

function AccountBar({ name, signOut }: { readonly name: string; readonly signOut: SignOut }): JSX.Element {
  const text = messages.value;
  return (
    <div class="account">
      <p>{fill(text.greeting, { name })}</p>
      <Button variant="text" press={() => void signOut.signOut()}>
        {text.signOutAction}
      </Button>
      <Alert message={signOut.failure.value} />
    </div>
  );
}

export function App({ logic }: { readonly logic: Logic }): JSX.Element {
  const CurrentScreen = screens[logic.view.screen.value];
  const name = logic.signOut.accountName.value;
  return (
    <>
      {isReading(logic) ? null : (
        <header>
          <p class="app-name">
            <Mark />
            {messages.value.appName}
          </p>
          {name === null ? null : <AccountBar name={name} signOut={logic.signOut} />}
        </header>
      )}
      <Notices logic={logic} />
      <CurrentScreen logic={logic} />
    </>
  );
}
