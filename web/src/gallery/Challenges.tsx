// The samples of the challenges: the challenge screen in each of its states, and the lines on the other screens.
import type { JSX } from "preact";

import { BalanceBlock } from "../components/BooksScreen";
import { ChallengeFrame, type ChallengeActions } from "../components/ChallengeScreen";
import { ChallengeNote, ChallengeWay } from "../components/ChallengeNote";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import {
  bookLineOf,
  booksLineOf,
  submittedLineOf,
  viewOf,
  type ChallengeView,
  type KnownChallenge,
  type WordQuestion,
} from "../logic";

const nothing = (): void => undefined;
const actions: ChallengeActions = {
  back: nothing,
  answer: nothing,
  answerQuestion: nothing,
  next: nothing,
  goTo: nothing,
};
const BOOK = "00000000-0000-4000-8000-00000000000b";
// A long title, so that the sentence of a speed shows how it wraps.
const TITLE = "The Town Mouse and the Country Mouse, and Other Tales of Aesop";

const speed: KnownChallenge = {
  id: "speed",
  kind: "reading_speed",
  state: "offered",
  points: 30,
  target: 115,
  usual: 100,
  lastDay: "2026-03-20",
  bookId: BOOK,
};
const week: KnownChallenge = {
  id: "week",
  kind: "weekly_reading_time",
  state: "offered",
  points: 40,
  target: 125,
  usual: 100,
  lastDay: "2026-03-20",
};

const question: WordQuestion = {
  id: "perched",
  text: "What does “perched” mean here?",
  options: ["Sitting on a high place", "Very thirsty", "Singing loudly"],
  rightOption: 0,
  quote: "A crow sat perched in a tree with a piece of cheese.",
  page: 1,
  askedAgain: true,
  word: "perched",
  explanation: "Sitting high up, as a bird does on a branch.",
  bookId: BOOK,
};

/** A check of five questions of which the first have an answer, so many of them right. */
function check(answered: number, right = answered): KnownChallenge {
  const questions = Array.from({ length: 5 }, (_, place) => ({
    ...question,
    id: String(place),
    ...(place < answered ? { chosenOption: place < right ? 0 : 1 } : {}),
  }));
  const state = right >= 4 ? "met" : "accepted";
  return { id: "words", kind: "earlier_words", state, points: 15, target: 4, lastDay: "2026-03-20", questions };
}

function shown(challenge: KnownChallenge, today = "2026-03-14", staying: string | null = null): ChallengeView {
  return viewOf(challenge, {
    today,
    locale: "en",
    titleOf: () => TITLE,
    languageOf: () => "en",
    staying,
  });
}

interface Sample {
  readonly name: string;
  readonly view: ChallengeView;
  readonly notSaved?: boolean;
}

const samples: readonly Sample[] = [
  { name: "offer-speed", view: shown(speed) },
  { name: "offer-week-last-day", view: shown(week, week.lastDay) },
  { name: "offer-words", view: shown({ ...check(0), state: "offered" }) },
  { name: "offer-not-saved", view: shown(week), notSaved: true },
  { name: "run-speed", view: shown({ ...speed, state: "accepted" }) },
  { name: "run-speed-progress", view: shown({ ...speed, state: "accepted", progress: 108 }) },
  { name: "run-week", view: shown({ ...week, state: "accepted" }) },
  { name: "run-week-progress", view: shown({ ...week, state: "accepted", progress: 60 }) },
  { name: "question", view: shown(check(0)) },
  { name: "question-answered", view: shown(check(1, 0), "2026-03-14", "0") },
  { name: "question-not-saved", view: shown(check(0)), notSaved: true },
  { name: "check-two-right", view: shown(check(5, 2)) },
  { name: "check-five-right", view: shown(check(5)) },
  { name: "met-speed", view: shown({ ...speed, state: "met" }) },
  { name: "met-week", view: shown({ ...week, state: "met" }) },
  { name: "none", view: { kind: "none" } },
];

/** The books screen, the book screen and the submitted screen with their line about a challenge. */
function OtherScreens(): JSX.Element {
  const running: KnownChallenge = { ...speed, state: "accepted", progress: 108 };
  return (
    <>
      <div class="window" data-sample="books-line">
        <ScreenFrame title="Books with a challenge" primary={{ label: "Open the book", act: nothing }}>
          <BalanceBlock
            balance="You have 240 dog-ears."
            streak="Your reading streak: 4 days."
            href="/themes"
            open={nothing}
          />
          <ChallengeWay line={booksLineOf(speed, false)} open={nothing} />
          <section class="current-book">
            <Cover url={null} title="The Fox and the Crow" size="large" />
          </section>
        </ScreenFrame>
      </div>
      <div class="window" data-sample="book-line">
        <ScreenFrame
          title="A book with a speed challenge"
          back={nothing}
          primary={{ label: "Start reading", act: nothing }}
          warning={<ChallengeNote line={bookLineOf(running, BOOK, "en")} />}
        >
          <p>You are at page 41 of 120.</p>
        </ScreenFrame>
      </div>
      <div class="window" data-sample="book-line-unfinished">
        <ScreenFrame title="A speed challenge and two unfinished" back={nothing}>
          <section class="part">
            {/* Looks as on the book screen, and stands below the group heading in the outline of the gallery. */}
            <h2 aria-level={3}>Go on reading?</h2>
            <p>You did not finish 2 reading sessions.</p>
            <ul class="unsaved-sessions">
              {["14 March, 16:00", "14 March, 19:00"].map((moment) => (
                <li class="unsaved-session" key={moment}>
                  <p>Started {moment}</p>
                  <div class="choices">
                    <Button press={nothing}>Go on</Button>
                  </div>
                </li>
              ))}
            </ul>
            <ChallengeNote line={bookLineOf(running, BOOK, "en")} />
            <div class="choices">
              <Button variant="text" press={nothing}>
                Start a new one
              </Button>
            </div>
          </section>
        </ScreenFrame>
      </div>
      <div class="window" data-sample="submitted-line">
        <ScreenFrame title="Well done, with a challenge" primary={{ label: "Done", act: nothing }}>
          <p class="hint">Your reading streak: 4 days.</p>
          <ChallengeNote line={submittedLineOf(running, false, "en")} />
          <p>Your summary is saved.</p>
        </ScreenFrame>
      </div>
    </>
  );
}

export function ChallengeScreens(): JSX.Element {
  return (
    <>
      {samples.map(({ name, view, notSaved = false }) => (
        <div class="window" key={name} data-sample={name}>
          <ChallengeFrame view={view} sending={false} notSaved={notSaved} actions={actions} heading="h3" />
        </div>
      ))}
      <OtherScreens />
    </>
  );
}
