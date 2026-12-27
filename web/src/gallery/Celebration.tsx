// The samples of a finished book: its celebration in each state, and the screens
// that lead to it. The data is that of a shown celebration.
import type { ComponentChildren, JSX } from "preact";

import { Celebration } from "../components/CelebrationScreen";
import { FinishedNote } from "../components/FinishBook";
import { Cover } from "../components/ui/Cover";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import {
  celebrationStatistics,
  statisticsOf,
  type ShownCelebration,
} from "../logic";

const nothing = (): void => undefined;

const FOX = "The Fox and the Crow";
const LONG = "The Town Mouse and the Country Mouse, and Other Tales of Aesop";

const picture = `data:image/svg+xml,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 3"><rect width="2" height="3" fill="#2f5d62"/><circle cx="1" cy="1.2" r="0.6" fill="#f2a900"/></svg>',
)}`;

const statistics = (values: Readonly<Record<string, number>>) =>
  statisticsOf(
    Object.entries(values).map(([key, value]) => ({ key, value })),
    celebrationStatistics,
    "en",
  );

const whole: ShownCelebration = {
  bookId: "gallery-finished",
  title: FOX,
  cover: picture,
  isNew: false,
  statistics: statistics({
    days_read: 6,
    reading_sessions: 24,
    average_pages: 5,
    reading_minutes: 512,
    points: 1280,
    words_learned: 7,
  }),
  notice: null,
  lines: [
    { message: "bookSpeedUp", values: { first: "98", last: "121" } },
    { message: "bookUnderstanding", values: { value: "85%" } },
  ],
};

const none = { statistics: [], notice: null, lines: [] } as const;

/** Each state of the celebration, by the name of its sample. */
const samples: Readonly<Record<string, ShownCelebration>> = {
  "celebration-all": whole,
  "celebration-new": { ...whole, isNew: true },
  "celebration-long": {
    ...whole,
    title: LONG,
    cover: null,
    lines: [
      { message: "bookInferentialDown", values: { first: "80%", last: "55%" } },
    ],
  },
  "celebration-short": {
    ...whole,
    statistics: statistics({
      days_read: 1,
      reading_sessions: 1,
      average_pages: 1,
      reading_minutes: 12,
      points: 25,
    }),
    lines: [
      { message: "celebrationWords", values: {} },
      { message: "celebrationTooFew", values: {} },
    ],
  },
  "celebration-words": { ...whole, lines: [] },
  "celebration-awaited": { ...whole, ...none, notice: "celebrationAwaited" },
  "celebration-offline": { ...whole, ...none, notice: "celebrationOffline" },
  "celebration-unread": { ...whole, ...none },
};

function Sample({
  name,
  children,
}: {
  readonly name: string;
  readonly children: ComponentChildren;
}): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      {children}
    </div>
  );
}

export function CelebrationSamples(): JSX.Element {
  return (
    <>
      {Object.entries(samples).map(([name, shown]) => (
        <Sample key={name} name={name}>
          {/* Each cover of a page needs its own name for motion. */}
          <Celebration
            shown={{ ...shown, bookId: name }}
            done={nothing}
            back={nothing}
            heading="h3"
          />
        </Sample>
      ))}
      <Sample name="book-finished">
        <ScreenFrame
          title={FOX}
          back={nothing}
          primary={{ label: "Start reading", act: nothing }}
        >
          <div class="session-book">
            <Cover url={picture} title={FOX} />
            <div class="about">
              <p class="author">Aesop</p>
            </div>
          </div>
          <FinishedNote open={nothing} />
        </ScreenFrame>
      </Sample>
      <Sample name="submitted-finished">
        <ScreenFrame
          title="Well done!"
          primary={{ label: "Done", act: nothing }}
        >
          <p>Your summary is saved.</p>
          <FinishedNote open={nothing} />
        </ScreenFrame>
      </Sample>
    </>
  );
}
