// The screens of a parent: the app bar with the way to the household, the household, a reader and their settings, and
// the parent's own screens, from the parts of those screens.
import { signal } from "@preact/signals";
import type { ComponentChildren, JSX } from "preact";

import { AppLanguage } from "../components/AppLanguage";
import { BookLanguages } from "../components/BookLanguages";
import { Members } from "../components/HouseholdScreen";
import { ReaderBook } from "../components/ReaderBook";
import { BookList, Sentence } from "../components/ReaderBooksScreen";
import { ReaderDays } from "../components/ReaderDays";
import { ReaderSessionParts } from "../components/ReaderSessionScreen";
import { BooksLink, GraphsLink, Overview, SettingsLink } from "../components/ReaderScreen";
import { ReaderSettings } from "../components/ReaderSettingsScreen";
import { OverTime } from "../components/StatisticsScreen";
import { Status } from "../components/ui/Notice";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { EndActions } from "../components/ui/EndActions";
import { Icon } from "../components/ui/Icon";
import { Link } from "../components/ui/Link";
import { Mark } from "../components/ui/Mark";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import {
  languageCodeOf,
  shownBookSessions,
  shownOverTime,
  shownOverview,
  shownReaderBook,
  shownReaderDays,
  type BookOfReader,
  type DayRead,
  type Earlier,
  type ReadingSessionOfReader,
  type ShownDays,
  type ShownReaderBook,
  type Member,
  type ReaderMember,
  type ReadingSessionStatistics,
  type ShownOverview,
  wordingAbout,
  shownReaderSession,
  type ReadingSessionInFull,
  type ShownReaderSession,
  type TierEditor,
} from "../logic";

const nothing = (): void => undefined;
// The overviews and the graphs are drawn on a fixed day, a Saturday.
const TODAY = "2026-03-14";
const DAY = 86_400_000;

function dayBefore(days: number): string {
  return new Date(Date.parse(TODAY) - days * DAY).toISOString().slice(0, 10);
}

function daysRead(...before: readonly number[]): readonly DayRead[] {
  return before.map((days) => ({ day: dayBefore(days), minutes: 25 }));
}

const fox = {
  id: "00000000-0000-4000-8000-000000000001",
  title: "The Fox and the Crow",
  author: "Aesop",
  language: languageCodeOf("en"),
  pageCount: 48,
  hasCover: false,
};
const long = "The Town Mouse and the Country Mouse and Everything That Happened to Them on Their Long Way Home";

function known<Value>(value: Value | null): Value {
  if (value === null) {
    throw new Error("English is a language of ISO 639-1.");
  }
  return value;
}
const english = known(fox.language);

function overviewOf(
  days: readonly DayRead[],
  streak: { readonly days: number; readonly lastDay: string } | undefined,
  book: { readonly title: string; readonly finished: boolean; readonly lastPage?: number },
): ShownOverview {
  const { title, ...rest } = book;
  const language = fox.language;
  if (language === null) {
    throw new Error("English is a language of ISO 639-1.");
  }
  return shownOverview(
    { days, streak, bookReadLast: { book: { ...fox, title, language }, ...rest } },
    { today: TODAY, locale: "en", coverOf: () => "" },
  );
}

const readToday = overviewOf(daysRead(2, 1, 0), { days: 3, lastDay: TODAY }, {
  title: fox.title,
  finished: false,
  lastPage: 21,
});
const notToday = overviewOf(daysRead(4, 1), { days: 1, lastDay: dayBefore(1) }, {
  title: fox.title,
  finished: false,
  lastPage: 21,
});
const streakOver = overviewOf(daysRead(9), { days: 1, lastDay: dayBefore(9) }, { title: long, finished: true });
const noReading = shownOverview({ days: [] }, { today: TODAY, locale: "en", coverOf: () => "" });

/** Thirty reading sessions that get a little faster, over the last months. */
function sessions(): readonly ReadingSessionStatistics[] {
  const language = fox.language;
  return language === null
    ? []
    : Array.from({ length: 30 }, (_, place) => ({
        bookId: fox.id,
        day: dayBefore((29 - place) * 4),
        language,
        startsBook: place === 0 || place === 18,
        statistics: [
          { key: "reading_minutes", value: 15 + (place % 4) * 5 },
          { key: "reading_speed", value: 90 + place * 2 },
          { key: "understanding", value: 66 + (place % 3) * 10 },
          { key: "words_learned", value: Math.floor(place / 5) },
        ],
      }));
}

const readerGraphs = shownOverTime({
  sessions: sessions(),
  days: sessions().map(({ day }) => ({ day, minutes: 20 })),
  goals: [],
  language: null,
  count: 30,
  today: TODAY,
  locale: "en",
  titleOf: () => fox.title,
  wording: wordingAbout("Bookworm"),
});

/** A reading session of a day or of a book, this many days before the fixed day. */
function session(
  days: number,
  hour: number,
  statistics: ReadingSessionOfReader["statistics"],
  told: { readonly title?: string; readonly handedIn?: boolean } = {},
): ReadingSessionOfReader {
  const day = dayBefore(days);
  return {
    id: `${day}-${String(hour)}`,
    book: { ...fox, title: told.title ?? fox.title, language: english },
    day,
    startedAt: `${day}T${String(hour).padStart(2, "0")}:05:00`,
    handedIn: told.handedIn ?? true,
    statistics,
  };
}

function figures(
  minutes: number,
  more: Readonly<Record<string, number>> = {},
): ReadingSessionOfReader["statistics"] {
  return Object.entries({ reading_minutes: minutes, ...more }).map(([key, value]) => ({ key, value }));
}

const full = figures(25, { pages: 4, understanding: 67, reading_speed: 112, unknown_words: 2, points: 19 });
const recent = [
  session(0, 16, figures(20, { understanding: 100, points: 14 })),
  session(0, 8, figures(5), { handedIn: false }),
  session(2, 19, figures(65, { understanding: 33, points: 31 }), { title: long }),
];
const earlier = [...recent, session(40, 17, full), session(400, 17, figures(15, { points: 6 }))];

const readerDays = shownReaderDays(recent, { today: TODAY });
const allDays = shownReaderDays(earlier, { today: TODAY, first: dayBefore(414) });
const oldDays = shownReaderDays([session(30, 17, full)], { today: TODAY });

interface ReaderSampleProps {
  readonly name: string;
  readonly shown: ShownOverview | null;
  readonly days?: ShownDays | null;
  readonly earlier?: Earlier;
}

function ReaderSample({ name, shown, days = null, earlier: more = "none" }: ReaderSampleProps): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Bookworm" back={nothing}>
        <SettingsLink href="/household/reader/settings" open={nothing} />
        <Status message={shown === null ? "readerReadingOffline" : null} />
        {shown === null ? null : <Overview shown={shown} level={3} />}
        <BooksLink href="/household/reader/books" open={nothing} />
        <GraphsLink href="/household/reader/graphs" open={nothing} />
        <ReaderDays
          heading="readerDaysTitle"
          none="readerDaysNone"
          shown={days}
          earlier={more}
          showEarlier={nothing}
          level={3}
          href="/household/reader/session"
          open={nothing}
        />
      </ScreenFrame>
    </Sample>
  );
}

const finding = { quote: "The fox sat under the tree and praised the crow's voice.", page: 12 };
const crowQuestion = {
  id: "who",
  text: "Who had the cheese first?",
  options: ["The crow", "The fox", "The farmer"],
  rightOption: 0,
  quote: "A crow sat on a branch with a piece of cheese in her beak.",
  page: 11,
  chosenOption: 0,
};
const sang = {
  ...crowQuestion,
  id: "why",
  text: "What made the crow open her beak?",
  options: ["She wanted to sing", "She was hungry", "She saw the farmer"],
  chosenOption: 1,
  quote: "She opened her beak to sing, and down fell the cheese.",
};
const learnt = {
  ...crowQuestion,
  id: "praise",
  text: "Why did the fox praise the crow?",
  options: ["To get the cheese", "To make a friend", "To hear a song"],
  chosenOption: 0,
  quote: "The fox wanted the cheese, so he praised her.",
};

function wordQuestion(id: string, word: string, askedAgain: boolean) {
  return {
    id,
    text: `What does “${word}” mean here?`,
    options: ["Kind words that are not meant", "A kind of bird", "Something to eat"],
    rightOption: 0,
    quote: `The crow liked the ${word}.`,
    page: 12,
    chosenOption: 0,
    askedAgain,
    word,
    explanation: `Here “${word}” means kind words that the fox does not mean.`,
    bookId: fox.id,
  };
}

const named = { language: english, bookId: fox.id, learned: false };

/** A reading session as the core server tells it to a parent, on the fixed day. */
function inFull(over: Partial<ReadingSessionInFull> = {}): ShownReaderSession {
  const answer: ReadingSessionInFull = {
    id: "session",
    state: "completed",
    startedAt: `${TODAY}T16:05:00`,
    stoppedAt: `${TODAY}T16:25:00`,
    day: TODAY,
    book: { ...fox, language: english },
    earned: {
      points: 19,
      parts: [
        { key: "reading", points: 10 },
        { key: "summary", points: 5 },
        { key: "right_answers", points: 4 },
      ],
    },
    ...over,
  };
  return shownReaderSession(answer, { today: TODAY, locale: "en", coverOf: () => "" });
}

const summary = { text: "The crow had a cheese. The fox asked for it, and the crow gave it to him." };

const whole = inFull({
  summary,
  summaryFindings: [
    { ...finding, kind: "misunderstanding", text: "The crow did not give the cheese: it fell when she sang." },
    { ...finding, kind: "missing", text: "The fox praised her voice to make her sing." },
  ],
  questions: [crowQuestion, sang],
  inferentialQuestions: [learnt],
  wordQuestions: [wordQuestion("own", "flattery", false), wordQuestion("again", "praise", true)],
  unknownWords: [
    { ...named, id: "flattery", text: "flattery", explanation: "Kind words that are not meant.", quote: "Flattery." },
    { ...named, id: "lantern", text: "lantern", explanation: "A lamp that you can carry." },
    { ...named, id: "perched", text: "perched" },
  ],
});
const unanswered = { ...sang, chosenOption: undefined as never };
const stillOpen = inFull({ summary, questions: [crowQuestion, unanswered], unknownWords: [] });
const noSummary = inFull();
const awaited = inFull({
  summary,
  questionsAwaited: true,
  unknownWords: [
    { ...named, id: "flattery", text: "flattery" },
    { ...named, id: "perched", text: "perched" },
  ],
});

function SessionSample({ name, shown }: { readonly name: string; readonly shown: ShownReaderSession | null }): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Reading session of Bookworm" back={nothing}>
        <Status message={shown === null ? "readerReadingOffline" : null} />
        {shown === null ? null : <ReaderSessionParts shown={shown} level={3} />}
      </ScreenFrame>
    </Sample>
  );
}

function bookOf(title: string, told: Partial<BookOfReader> = {}): ShownReaderBook {
  const book = { ...fox, id: `book-${title}`, title, language: english };
  return shownReaderBook({ book, statistics: [], figures: [], usualFigures: [], ...told }, "en", () => "");
}

const totals = figures(95, { reading_sessions: 4, pages: 21, points: 64 });
const usual = [
  { key: "understanding", value: 80 },
  { key: "reading_speed", value: 104 },
  { key: "unknown_words_rate", value: 25 },
];
const foxBook = bookOf(fox.title, {
  lastPage: 21,
  statistics: totals,
  figures: [
    { key: "understanding", value: 67 },
    { key: "reading_speed", value: 112 },
    { key: "unknown_words_rate", value: 41 },
  ],
  usualFigures: usual,
});
const books = [
  foxBook,
  bookOf("The Hare and the Tortoise", { lastPage: 8, statistics: totals, usualFigures: usual.slice(0, 2) }),
  bookOf(long, { finishedAt: "2026-03-01T10:00:00Z", statistics: totals }),
  bookOf("The Lion and the Mouse"),
];
const hint = { message: "readerFiguresHint", values: { reader: "Bookworm" } } as const;
const unchanged = async (): Promise<void> => Promise.resolve();
const bookLanguages = ["nl", "en"].flatMap((code) => languageCodeOf(code) ?? []);

const tierNames = { starter: "tierStarter", explorer: "tierExplorer", navigator: "tierNavigator" } as const;

/** The tier field of a reader with this birth date, or none where it is empty. */
function tierOf(
  birthDate: string,
  byAge: keyof typeof tierNames,
  given: "" | keyof typeof tierNames,
  summaryHint: "tierAsksNoSummary" | "tierAsksSkippableSummary" | "tierAsksSummary",
): TierEditor {
  return {
    birthDate: signal(birthDate),
    choices: signal([
      { value: "", name: tierNames[byAge], byAge: true },
      ...(["starter", "explorer", "navigator"] as const).map((tier) => ({
        value: tier,
        name: tierNames[tier],
        byAge: false,
      })),
    ]),
    chosen: signal(given),
    hint: signal(summaryHint),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    setBirthDate: unchanged,
    choose: unchanged,
  };
}

const reader: ReaderMember = {
  id: "reader",
  name: "Bookworm",
  role: "reader",
  appLanguage: {
    chosen: signal(""),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    choose: unchanged,
  },
  editor: {
    languages: signal(bookLanguages),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    add: unchanged,
    remove: unchanged,
  },
  tier: tierOf("2018-03-14", "starter", "", "tierAsksNoSummary"),
  appLanguageText: signal("Same as this device"),
  bookLanguageNames: signal(["Dutch", "English"]),
};

const members: readonly Member[] = [
  reader,
  { ...reader, id: "long", name: "Bartholomew-Maximilian the Second Bookworm" },
  { id: "parent", name: "Storyteller", role: "parent" },
  { id: "other", name: "Owl", role: "parent" },
];

function Sample({ name, children }: { readonly name: string; readonly children: ComponentChildren }): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      {children}
    </div>
  );
}

/** The app bar of a parent with the goal vocabulary, which has four ways. */
function AppBar(): JSX.Element {
  return (
    <header>
      <p class="app-name">
        <Mark />
        Dogear
      </p>
      <div class="app-links">
        <Link variant="account" href="/words" name="Your words" open={nothing}>
          <Icon name="words" />
        </Link>
        <Link variant="account" href="/statistics" name="Your progress" open={nothing}>
          <Icon name="graph" />
        </Link>
        <Link variant="account" href="/household" name="The household" current open={nothing}>
          <Icon name="people" />
        </Link>
        <Link variant="account" href="/account" name="Your account" open={nothing}>
          <span aria-hidden="true">S</span>
        </Link>
      </div>
    </header>
  );
}

interface SettingsSampleProps {
  readonly name: string;
  readonly editing: boolean;
  readonly tier?: TierEditor;
}

function SettingsSample({ name, editing, tier = reader.tier }: SettingsSampleProps): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Settings of Bookworm" back={nothing}>
        <ReaderSettings
          reader={{ ...reader, tier }}
          editing={editing}
          action={editing ? "doneAction" : "readerSettingsEdit"}
          toggle={nothing}
          // Below the heading of the group in the outline of the gallery, which gives it the look of the screen.
          level={3}
        />
      </ScreenFrame>
    </Sample>
  );
}

export function HouseholdSamples(): JSX.Element {
  return (
    <>
      <Sample name="parent-app-bar">
        <AppBar />
      </Sample>
      <Sample name="parent-household">
        <ScreenFrame title="The household" back={nothing}>
          <Members members={members} href="/household/reader" open={nothing} />
        </ScreenFrame>
      </Sample>
      <ReaderSample name="parent-reader" shown={readToday} days={readerDays} earlier="offered" />
      <ReaderSample name="parent-reader-not-today" shown={notToday} />
      <ReaderSample name="parent-reader-streak-over" shown={streakOver} days={oldDays} earlier="offered" />
      <ReaderSample name="parent-reader-none" shown={noReading} />
      <ReaderSample name="parent-reader-offline" shown={null} />
      <ReaderSample name="parent-reader-earlier" shown={readToday} days={allDays} />
      <Sample name="parent-reader-books">
        <ScreenFrame title="Books of Bookworm" back={nothing}>
          <Sentence line={hint} hint />
          <BookList books={books} href="/household/reader/book" open={nothing} level={3} />
        </ScreenFrame>
      </Sample>
      <Sample name="parent-reader-books-none">
        <ScreenFrame title="Books of Bookworm" back={nothing}>
          <Sentence line={{ message: "readerBooksNone", values: { reader: "Bookworm" } }} />
        </ScreenFrame>
      </Sample>
      <Sample name="parent-reader-book">
        <ScreenFrame title={fox.title} back={nothing}>
          <Sentence line={hint} hint />
          <ReaderBook book={foxBook} title={<p class="about">{foxBook.title}</p>} />
          <ReaderDays
            heading="readerBookSessionsTitle"
            none="readerBookSessionsNone"
            shown={shownBookSessions(
              [session(0, 16, full), session(1, 9, figures(5), { handedIn: false }), session(12, 17, full)],
              TODAY,
            )}
            earlier="offered"
            showEarlier={nothing}
            level={3}
            href="/household/reader/book/session"
            open={nothing}
          />
        </ScreenFrame>
      </Sample>
      <SessionSample name="parent-reader-session" shown={whole} />
      <SessionSample name="parent-reader-session-open" shown={stillOpen} />
      <SessionSample name="parent-reader-session-no-summary" shown={noSummary} />
      <SessionSample name="parent-reader-session-awaited" shown={awaited} />
      <SessionSample name="parent-reader-session-offline" shown={null} />
      <Sample name="parent-reader-graphs">
        <ScreenFrame title="Graphs of Bookworm" back={nothing}>
          {readerGraphs === null ? null : (
            <OverTime shown={readerGraphs} chooseLanguage={nothing} chooseAverage={nothing} heading="h3" />
          )}
        </ScreenFrame>
      </Sample>
      <SettingsSample name="parent-reader-settings" editing={false} />
      <SettingsSample
        name="parent-reader-settings-above"
        editing={false}
        tier={tierOf("2018-03-14", "starter", "navigator", "tierAsksSummary")}
      />
      <SettingsSample
        name="parent-reader-settings-below"
        editing={false}
        tier={tierOf("2010-03-14", "navigator", "explorer", "tierAsksSkippableSummary")}
      />
      <SettingsSample
        name="parent-reader-settings-no-birth-date"
        editing={false}
        tier={tierOf("", "navigator", "", "tierAsksSummary")}
      />
      <SettingsSample name="parent-reader-settings-edit" editing />
      <Sample name="parent-account">
        <ScreenFrame title="Your account" back={nothing}>
          <p>Hello, Storyteller.</p>
          <AppLanguage editor={reader.appLanguage} />
          <BookLanguages editor={reader.editor} title="Languages of your books" level={3} />
          <EndActions>
            <Button press={nothing}>Sign out</Button>
          </EndActions>
        </ScreenFrame>
      </Sample>
      <Sample name="parent-books">
        <ScreenFrame title="Books" primary={{ label: "Open the book", act: nothing }}>
          <section class="current-book">
            <Cover url={null} title="The Town Mouse and the Country Mouse" size="large" />
            <h2 aria-level={3}>The Town Mouse and the Country Mouse</h2>
            <p class="author">Aesop</p>
          </section>
        </ScreenFrame>
      </Sample>
    </>
  );
}
