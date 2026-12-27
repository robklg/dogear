// The samples of the statistics over time: graphs by themselves and the
// statistics screen in its states. The data comes from a fixed calculation.
import type { JSX } from "preact";

import { CollectionLink, OverTime } from "../components/StatisticsScreen";
import { BarGraph, LineGraph } from "../components/ui/Graph";
import { Status } from "../components/ui/Notice";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import {
  languageCodeOf,
  shownOverTime,
  type DayRead,
  type LanguageCode,
  type ReadingSessionStatistics,
} from "../logic";
import type { MessageKey } from "../messages";

const nothing = (): void => undefined;
const TODAY = "2026-03-14";
const DAY = 86_400_000;

const books = ["The Fox and the Crow", "The Tortoise and the Hare", "The Lion and the Mouse", "The Ant and the Grasshopper"];

interface History {
  readonly count: number;
  /** How many days before today the first one was. */
  readonly since: number;
  /** The words a minute at the start and at the end. */
  readonly speed: readonly [number, number];
  /** The places in the history of the reading sessions that start a book. */
  readonly starts: readonly number[];
  /** Every nth reading session is in a second language. None without it. */
  readonly secondLanguage?: number;
}

/** Numbers that go up and down in the same way each time. */
const wiggle = (nth: number, spread: number): number => ((nth * 37) % (2 * spread + 1)) - spread;

function language(code: string): LanguageCode {
  const found = languageCodeOf(code);
  if (found === null) {
    throw new Error("The gallery names a language that does not exist.");
  }
  return found;
}

function historyOf({ count, since, speed: [from, to], starts, secondLanguage }: History): ReadingSessionStatistics[] {
  return Array.from({ length: count }, (_, nth) => {
    const part = count === 1 ? 0 : nth / (count - 1);
    const day = new Date(Date.parse(`${TODAY}T00:00:00.000Z`) - Math.round(since * (1 - part)) * DAY);
    const isSecond = secondLanguage !== undefined && nth % secondLanguage === 1;
    return {
      bookId: String(starts.filter((start) => start <= nth).length % books.length),
      day: day.toISOString().slice(0, 10),
      language: language(isSecond ? "nl" : "en"),
      startsBook: starts.includes(nth),
      statistics: [
        { key: "reading_minutes", value: 20 + wiggle(nth, 12) },
        { key: "reading_speed", value: Math.round(from + (to - from) * part) + wiggle(nth, 14) },
        { key: "understanding", value: nth % 5 === 0 ? 67 : 100 },
        { key: "right_inferential_answers", value: nth % 3 === 0 ? 50 : 100 },
      ],
    };
  });
}

/** The history with a count of learned words that grows to the given number, one word at a time. */
function withWords(sessions: readonly ReadingSessionStatistics[], learned: number): ReadingSessionStatistics[] {
  return sessions.map((session, nth) => ({
    ...session,
    statistics: [
      ...session.statistics,
      { key: "words_learned", value: Math.floor((learned * (nth + 1)) / sessions.length) },
    ],
  }));
}

const longStarts = [0, 14, 33, 38, 61, 79];
const rising = historyOf({ count: 101,since: 330, speed: [95, 150], starts: longStarts, secondLanguage: 7 });
const falling = historyOf({ count: 70, since: 300, speed: [150, 100], starts: [0, 24, 50] });
const few = historyOf({ count: 3, since: 9, speed: [100, 110], starts: [0, 2] });
const month = historyOf({ count: 24, since: 27, speed: [100, 130], starts: [0, 17, 21] });

interface SampleProps {
  readonly title: string;
  readonly sessions?: readonly ReadingSessionStatistics[];
  readonly goals?: readonly string[];
  readonly notice?: MessageKey;
  /** The days read, where they are not those of the reading sessions. */
  readonly days?: readonly DayRead[];
}

/** The days read of handed-in reading sessions alone. */
function daysOf(sessions: readonly ReadingSessionStatistics[]): readonly DayRead[] {
  const minutes = new Map<string, number>();
  for (const { day, statistics } of sessions) {
    const read = statistics.find(({ key }) => key === "reading_minutes")?.value ?? 0;
    minutes.set(day, (minutes.get(day) ?? 0) + read);
  }
  return [...minutes].map(([day, total]) => ({ day, minutes: total }));
}

function Sample({ title, sessions = [], days, goals = [], notice }: SampleProps): JSX.Element {
  const shown = shownOverTime({
    days: days ?? daysOf(sessions),
    sessions,
    goals,
    language: null,
    count: 30,
    today: TODAY,
    locale: "en",
    titleOf: (bookId) => books[Number(bookId)] ?? null,
  });
  return (
    <div class="window">
      <ScreenFrame title={title} back={nothing}>
        <Status message={notice ?? null} />
        {shown === null ? null : <CollectionLink href="/words" open={nothing} />}
        {shown === null ? null : (
          <OverTime shown={shown} chooseLanguage={nothing} chooseAverage={nothing} heading="h3" />
        )}
      </ScreenFrame>
    </div>
  );
}

export function ProgressScreens(): JSX.Element {
  return (
    <>
      <Sample title="Progress with a goal" sessions={rising} goals={["reading_speed"]} />
      <Sample title="Progress with a change down" sessions={falling} goals={["reading_speed", "comprehension"]} />
      <Sample title="Progress without a goal" sessions={falling} />
      <Sample title="Progress after a few reading sessions" sessions={few} goals={["reading_speed"]} />
      <Sample title="Progress after a month of reading" sessions={month} goals={["reading_speed"]} />
      <Sample title="Progress with a year of words" sessions={withWords(rising, 34)} goals={["vocabulary"]} />
      <Sample title="Progress with one word" sessions={withWords(month, 1)} goals={["vocabulary"]} />
      <Sample title="Progress with no word yet" sessions={month} goals={["vocabulary"]} />
      <Sample title="Progress before the first reading session" notice="statisticsEmpty" />
      <Sample title="Progress out of reach" notice="statisticsOffline" />
      <Sample
        title="Progress with days read and no handed-in reading session"
        days={[{ day: "2026-03-10", minutes: 25 }, { day: "2026-03-12", minutes: 12 }]}
      />
    </>
  );
}

const months = [
  { place: 0.04, name: "Apr" },
  { place: 0.29, name: "Jul" },
  { place: 0.54, name: "Oct" },
  { place: 0.79, name: "Jan" },
];
const line = Array.from({ length: 30 }, (_, nth) => ({ x: 0.1 + nth * 0.03, y: 0.6 - nth * 0.008 - wiggle(nth, 3) / 100 }));
const marks = [
  { place: 0.1, number: 1, showsNumber: true },
  { place: 0.55, number: 2, showsNumber: true },
  { place: 0.57, number: 3, showsNumber: false },
  { place: 0.9, number: 4, showsNumber: true },
];
const heights = Array.from({ length: 52 }, (_, week) => (week % 9 === 0 ? 0 : ((week * 5) % 8) / 8));

export function GraphSamples(): JSX.Element {
  return (
    <>
      <LineGraph name="A line with marks close together" top="150" points={line} marks={marks} months={months} />
      <LineGraph name="A line of one point" top="150" points={[{ x: 0.99, y: 0.3 }]} marks={[]} low months={months} />
      <BarGraph name="Bars of the weeks" top="7" heights={heights} months={months} />
    </>
  );
}
