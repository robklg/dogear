import type { JSX } from "preact";

import type { Logic, ShownOverview } from "../logic";
import { fill, messages } from "../messages";
import { HouseholdNotice } from "./HouseholdScreen";
import { ReaderDays } from "./ReaderDays";
import { Cover } from "./ui/Cover";
import { Link } from "./ui/Link";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";

interface WayProps {
  readonly href: string;
  readonly open: () => void;
}

/** The way to the settings of a reader. */
export function SettingsLink({ href, open }: WayProps): JSX.Element {
  return (
    <Link href={href} open={open}>
      {messages.value.readerSettingsLink}
    </Link>
  );
}

/** The way to the graphs of a reader. */
export function GraphsLink({ href, open }: WayProps): JSX.Element {
  return (
    <Link href={href} open={open}>
      {messages.value.readerGraphsLink}
    </Link>
  );
}

/** The way to the books of a reader. */
export function BooksLink({ href, open }: WayProps): JSX.Element {
  return (
    <Link href={href} open={open}>
      {messages.value.readerBooksLink}
    </Link>
  );
}

/** The level of the headings of the parts: one lower where a page holds several screens, as the gallery does. */
type Level = 2 | 3;

type Reading = Extract<ShownOverview, { kind: "reading" }>;

function Line({ line }: { readonly line: Reading["streak"] }): JSX.Element | null {
  return line === null ? null : <p>{fill(messages.value[line.message], line.values)}</p>;
}

function BookReadLast({ book, level }: { readonly book: Reading["book"]; readonly level: Level }): JSX.Element | null {
  if (book === null) {
    return null;
  }
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section class="part">
      <Heading class="part-title">{messages.value.readerBookTitle}</Heading>
      <div class="session-book">
        <Cover url={book.cover} title={book.title} />
        <div>
          <p class="about">{book.title}</p>
          {book.author === null ? null : <p class="author">{book.author}</p>}
          <Line line={book.place} />
        </div>
      </div>
    </section>
  );
}

interface OverviewProps {
  readonly shown: ShownOverview;
  readonly level?: Level;
}

/** The reading of a reader at a glance. It takes shown data, so the gallery draws it without a core server. */
export function Overview({ shown, level = 2 }: OverviewProps): JSX.Element {
  const text = messages.value;
  if (shown.kind === "none") {
    return <p>{text.readerNoReading}</p>;
  }
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <>
      <div class="part">
        <Line line={shown.today} />
        <Line line={shown.streak} />
      </div>
      <section class="part">
        <Heading class="part-title">{text.weeksNow}</Heading>
        <Statistics statistics={shown.week} />
      </section>
      <BookReadLast book={shown.book} level={level} />
    </>
  );
}

/**
 * What a parent is told of the chosen reader: after the way to their settings the overview, the ways to their books
 * and graphs, and the days.
 */
function OfReader({ logic }: { readonly logic: Logic }): JSX.Element {
  const { navigation, readerOverview, readerDays } = logic;
  const shown = readerOverview.shown.value;
  return (
    <>
      <SettingsLink
        href={navigation.pathOf("readerSettings")}
        open={() => {
          navigation.open("readerSettings");
        }}
      />
      <Status message={readerOverview.notice.value} />
      {shown === null ? null : <Overview shown={shown} />}
      <BooksLink
        href={navigation.pathOf("readerBooks")}
        open={() => {
          navigation.open("readerBooks");
        }}
      />
      <GraphsLink
        href={navigation.pathOf("readerGraphs")}
        open={() => {
          navigation.open("readerGraphs");
        }}
      />
      <Status message={readerDays.notice.value} />
      <ReaderDays
        heading="readerDaysTitle"
        none="readerDaysNone"
        shown={readerDays.shown.value}
        earlier={readerDays.earlier.value}
        showEarlier={readerDays.showEarlier}
        href={navigation.pathOf("readerSession")}
        open={(readingSessionId) => {
          logic.readerSession.choose(readingSessionId, "readerSession");
        }}
      />
    </>
  );
}

/** The screen of the chosen reader. */
export function ReaderScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { household, navigation } = logic;
  const reader = household.reader.value;
  return (
    <ScreenFrame title={reader?.name ?? messages.value.roleReader} back={navigation.back}>
      <HouseholdNotice household={household} />
      {reader === null ? null : <OfReader logic={logic} />}
    </ScreenFrame>
  );
}
