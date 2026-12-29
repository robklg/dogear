import type { JSX } from "preact";

import { sessionScreens, type Logic, type Screen } from "../logic";
import { messages } from "../messages";
import { AccountScreen } from "./AccountScreen";
import { BookScreen } from "./BookScreen";
import { BooksScreen } from "./BooksScreen";
import { CelebrationScreen } from "./CelebrationScreen";
import { ChallengeScreen } from "./ChallengeScreen";
import { CheckBookScreen } from "./CheckBookScreen";
import { CheckingScreen } from "./CheckingScreen";
import { CollectionScreen } from "./CollectionScreen";
import { FindBookScreen } from "./FindBookScreen";
import { HouseholdScreen } from "./HouseholdScreen";
import { Notices } from "./Notices";
import { OnboardingScreen } from "./OnboardingScreen";
import { QuizScreen } from "./QuizScreen";
import { ReaderBookScreen } from "./ReaderBookScreen";
import { ReaderBooksScreen } from "./ReaderBooksScreen";
import { ReaderGraphsScreen } from "./ReaderGraphsScreen";
import { ReaderScreen } from "./ReaderScreen";
import { ReaderSessionScreen } from "./ReaderSessionScreen";
import { ReaderSettingsScreen } from "./ReaderSettingsScreen";
import { ReadingScreen } from "./ReadingScreen";
import { ScanScreen } from "./ScanScreen";
import { SignInScreen } from "./SignInScreen";
import { SubmittedScreen } from "./SubmittedScreen";
import { SummaryScreen } from "./SummaryScreen";
import { ThemesScreen } from "./ThemesScreen";
import { StatisticsScreen } from "./StatisticsScreen";
import { WordsScreen } from "./WordsScreen";
import { Icon } from "./ui/Icon";
import { Link } from "./ui/Link";
import { Mark } from "./ui/Mark";

// One component per screen, so a screen that appears is new on the page and
// takes the focus.
const screens: Readonly<Record<Screen, (props: { readonly logic: Logic }) => JSX.Element>> = {
  checkingSignIn: CheckingScreen,
  signIn: SignInScreen,
  onboarding: OnboardingScreen,
  books: BooksScreen,
  book: BookScreen,
  questions: QuizScreen,
  celebration: CelebrationScreen,
  findBook: FindBookScreen,
  checkBook: CheckBookScreen,
  account: AccountScreen,
  household: HouseholdScreen,
  householdReader: ReaderScreen,
  readerSettings: ReaderSettingsScreen,
  readerGraphs: ReaderGraphsScreen,
  readerBooks: ReaderBooksScreen,
  readerBook: ReaderBookScreen,
  readerSession: ReaderSessionScreen,
  readerBookSession: ReaderSessionScreen,
  themes: ThemesScreen,
  statistics: StatisticsScreen,
  collection: CollectionScreen,
  challenge: ChallengeScreen,
  reading: ReadingScreen,
  scan: ScanScreen,
  nameWords: WordsScreen,
  summary: SummaryScreen,
  submitted: SubmittedScreen,
};

// A reader who reads is asked for nothing, so the app bar waits.
function isReading(logic: Logic): boolean {
  return logic.view.screen.value === "reading";
}

/**
 * Whether a reading session takes the screen from the path, so a link would do
 * nothing: on its screens, and on the celebration that opened over one.
 */
function isOfSession(logic: Logic): boolean {
  return sessionScreens.includes(logic.view.screen.value) || logic.celebration.isOverSession.value;
}

function AccountLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const initial = logic.signOut.accountInitial.value;
  const { navigation } = logic;
  return initial === null || isOfSession(logic) ? null : (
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

/** The way to the household, for a parent, while the app bar offers the account (SCREEN-098). */
function HouseholdLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const { navigation, view, signOut } = logic;
  return !view.isParent.value || signOut.accountInitial.value === null || isOfSession(logic) ? null : (
    <Link
      variant="account"
      href={navigation.pathOf("household")}
      name={messages.value.householdTitle}
      current={view.screen.value === "household"}
      open={() => {
        navigation.open("household");
      }}
    >
      <Icon name="people" />
    </Link>
  );
}

/** Whether the app bar offers the ways to what a reader looks up: with the account, apart from the onboarding. */
function hasReaderLinks(logic: Logic): boolean {
  const screen = logic.view.screen.value;
  return logic.signOut.accountInitial.value !== null && !isOfSession(logic) && screen !== "onboarding";
}

/** The way to the statistics (SCREEN-063). */
function ProgressLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const { navigation, view } = logic;
  const screen = view.screen.value;
  return !hasReaderLinks(logic) ? null : (
    <Link
      variant="account"
      href={navigation.pathOf("statistics")}
      name={messages.value.statisticsTitle}
      current={screen === "statistics"}
      open={() => {
        navigation.open("statistics");
      }}
    >
      <Icon name="graph" />
    </Link>
  );
}

/** The way to the collection, for an account that practises vocabulary (SCREEN-074). */
function WordsLink({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const { navigation, view, collection } = logic;
  const screen = view.screen.value;
  return !hasReaderLinks(logic) || !collection.offered.value ? null : (
    <Link
      variant="account"
      href={navigation.pathOf("collection")}
      name={messages.value.collectionTitle}
      current={screen === "collection"}
      open={() => {
        navigation.open("collection");
      }}
    >
      <Icon name="words" />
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
          <div class="app-links">
            <WordsLink logic={logic} />
            <ProgressLink logic={logic} />
            <HouseholdLink logic={logic} />
            <AccountLink logic={logic} />
          </div>
        </header>
      )}
      <Notices logic={logic} />
      <CurrentScreen logic={logic} />
    </>
  );
}
