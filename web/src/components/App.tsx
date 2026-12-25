import type { JSX } from "preact";

import type { Logic, Screen } from "../logic";
import { messages } from "../messages";
import { AccountScreen } from "./AccountScreen";
import { BookScreen } from "./BookScreen";
import { BooksScreen } from "./BooksScreen";
import { CheckBookScreen } from "./CheckBookScreen";
import { CheckingScreen } from "./CheckingScreen";
import { FindBookScreen } from "./FindBookScreen";
import { HouseholdScreen } from "./HouseholdScreen";
import { Notices } from "./Notices";
import { QuizScreen } from "./QuizScreen";
import { ReadingScreen } from "./ReadingScreen";
import { ScanScreen } from "./ScanScreen";
import { SignInScreen } from "./SignInScreen";
import { SubmittedScreen } from "./SubmittedScreen";
import { SummaryScreen } from "./SummaryScreen";
import { UnfinishedScreen } from "./UnfinishedScreen";
import { Link } from "./ui/Link";
import { Mark } from "./ui/Mark";

// One component per screen, so a screen that appears is new on the page and
// takes the focus.
const screens: Readonly<Record<Screen, (props: { readonly logic: Logic }) => JSX.Element>> = {
  checkingSignIn: CheckingScreen,
  signIn: SignInScreen,
  books: BooksScreen,
  unfinished: UnfinishedScreen,
  book: BookScreen,
  questions: QuizScreen,
  findBook: FindBookScreen,
  checkBook: CheckBookScreen,
  account: AccountScreen,
  household: HouseholdScreen,
  reading: ReadingScreen,
  scan: ScanScreen,
  summary: SummaryScreen,
  submitted: SubmittedScreen,
};

// A reader who reads is asked for nothing, so the app bar waits.
function isReading(logic: Logic): boolean {
  return logic.view.screen.value === "reading";
}

const sessionScreens: readonly Screen[] = ["reading", "scan", "summary", "submitted"];

function AccountLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const initial = logic.signOut.accountInitial.value;
  const { navigation } = logic;
  // A reading session takes the screen from the path, so a link to the account would do nothing.
  return initial === null || sessionScreens.includes(logic.view.screen.value) ? null : (
    <Link
      variant="account"
      href={navigation.pathOf("account")}
      name={messages.value.accountTitle}
      current={logic.view.screen.value === "account"}
      open={() => {
        navigation.open("account");
      }}
    >
      <span aria-hidden="true">{initial}</span>
    </Link>
  );
}

export function App({ logic }: { readonly logic: Logic }): JSX.Element {
  const CurrentScreen = screens[logic.view.screen.value];
  return (
    <>
      {isReading(logic) ? null : (
        <header>
          <p class="app-name">
            <Mark />
            {messages.value.appName}
          </p>
          <AccountLink logic={logic} />
        </header>
      )}
      <Notices logic={logic} />
      <CurrentScreen logic={logic} />
    </>
  );
}
