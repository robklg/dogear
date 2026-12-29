// The screens of a parent: the app bar with the way to the household, the household, a reader and their settings, and
// the parent's own screens, from the parts of those screens.
import { signal } from "@preact/signals";
import type { ComponentChildren, JSX } from "preact";

import { AppLanguage } from "../components/AppLanguage";
import { BookLanguages } from "../components/BookLanguages";
import { Members } from "../components/HouseholdScreen";
import { GraphsLink, Overview, SettingsLink } from "../components/ReaderScreen";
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
  shownOverTime,
  shownOverview,
  type DayRead,
  type Member,
  type ReaderMember,
  type ReadingSessionStatistics,
  type ShownOverview,
  wordingAbout,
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

function ReaderSample({ name, shown }: { readonly name: string; readonly shown: ShownOverview | null }): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Bookworm" back={nothing}>
        <SettingsLink href="/household/reader/settings" open={nothing} />
        <Status message={shown === null ? "readerReadingOffline" : null} />
        {shown === null ? null : <Overview shown={shown} level={3} />}
        <GraphsLink href="/household/reader/graphs" open={nothing} />
      </ScreenFrame>
    </Sample>
  );
}
const unchanged = async (): Promise<void> => Promise.resolve();
const bookLanguages = ["nl", "en"].flatMap((code) => languageCodeOf(code) ?? []);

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
  tier: {
    birthDate: signal("2018-03-14"),
    choices: signal([
      { value: "", name: "tierStarter" },
      { value: "explorer", name: "tierExplorer" },
    ] as const),
    chosen: signal(""),
    canAskSummary: signal(false),
    pending: signal(false),
    failure: signal(null),
    clearFailure: nothing,
    setBirthDate: unchanged,
    choose: unchanged,
  },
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

function SettingsSample({ name, editing }: { readonly name: string; readonly editing: boolean }): JSX.Element {
  return (
    <Sample name={name}>
      <ScreenFrame title="Settings of Bookworm" back={nothing}>
        <ReaderSettings
          reader={reader}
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
      <ReaderSample name="parent-reader" shown={readToday} />
      <ReaderSample name="parent-reader-not-today" shown={notToday} />
      <ReaderSample name="parent-reader-streak-over" shown={streakOver} />
      <ReaderSample name="parent-reader-none" shown={noReading} />
      <ReaderSample name="parent-reader-offline" shown={null} />
      <Sample name="parent-reader-graphs">
        <ScreenFrame title="Graphs of Bookworm" back={nothing}>
          {readerGraphs === null ? null : (
            <OverTime shown={readerGraphs} chooseLanguage={nothing} chooseAverage={nothing} heading="h3" />
          )}
        </ScreenFrame>
      </Sample>
      <SettingsSample name="parent-reader-settings" editing={false} />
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
