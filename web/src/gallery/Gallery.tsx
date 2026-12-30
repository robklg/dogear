// Every component in every state, for a person who builds a screen. The
// development app shows it at /gallery, and a build leaves it out.
import { signal } from "@preact/signals";
import type { ComponentChildren, JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { AskFirst } from "../components/AskFirst";
import { WriteSummary } from "../components/BookScreen";
import { BalanceBlock } from "../components/BooksScreen";
import { Skip } from "../components/SummaryScreen";
import { CoverView } from "../components/CoverView";
import { Findings } from "../components/Findings";
import { Asked } from "../components/QuizScreen";
import { Goals } from "../components/Goals";
import { KeptPhotosNote } from "../components/KeptPhotosNote";
import { AccountNotes } from "../components/AccountNotes";
import { OnboardingStep } from "../components/OnboardingScreen";
import { Theme } from "../components/Theme";
import { BeingRead } from "../components/ui/BeingRead";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { EndActions } from "../components/ui/EndActions";
import { CheckField, DateField, SelectField, TextArea, TextField } from "../components/ui/Field";
import { Figure } from "../components/ui/Figure";
import { Icon } from "../components/ui/Icon";
import { Link } from "../components/ui/Link";
import { Mark } from "../components/ui/Mark";
import { Alert, AlertToDismiss, Status } from "../components/ui/Notice";
import { Score } from "../components/ui/Score";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { Spine } from "../components/ui/Spine";
import { Statistics } from "../components/ui/Statistics";
import {
  bookStatistics,
  colourOfTitle,
  finishedBookStatistics,
  lookOf,
  scoreOf,
  statisticsOf,
  themes,
  thicknessOf,
  type Theme as ThemeName,
  type GoalsEditor,
  type ShownScore,
  type ShownFinding,
  type ShownQuestion,
  type Skill,
  type SpineShown,
  type ThemeEditor,
} from "../logic";
import type { MessageKey } from "../messages";
import { CelebrationSamples } from "./Celebration";
import { ChallengeScreens } from "./Challenges";
import "./gallery.css";
import { HouseholdSamples } from "./Household";
import { GraphSamples, ProgressScreens } from "./Progress";
import { ReadingCameraSamples } from "./ReadingCamera";
import { ScanSamples } from "./Scan";
import { ThemeSamples } from "./Themes";
import { WordScreens } from "./Words";

const nothing = (): void => undefined;
// An address that serves no picture, so the plain cover shows.
const brokenPicture = "/gallery/no-such-picture";

const picture = `data:image/svg+xml,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 3"><path fill="#2f5d62" d="M0 0h2v3H0z"/></svg>',
)}`;
const languages = [
  { value: "nl", label: "Dutch" },
  { value: "en", label: "English" },
];

const statistics = statisticsOf(
  [
    { key: "reading_sessions", value: 12 },
    { key: "reading_minutes", value: 265 },
    { key: "pages", value: 96 },
    { key: "points", value: 540 },
  ],
  bookStatistics,
  "en",
);
const finishedStatistics = statisticsOf(
  [
    { key: "reading_minutes", value: 265 },
    { key: "reading_sessions", value: 12 },
  ],
  finishedBookStatistics,
  "en",
);

const inferential: ShownQuestion = {
  number: "4",
  count: "5",
  text: "Why did the fox ask the crow to sing?",
  hint: "inferentialHint",
  options: [
    { text: "To get the cheese", mark: "none" },
    { text: "To learn a song", mark: "none" },
    { text: "To make a friend", mark: "none" },
  ],
  result: null,
  source: { message: "tellsYouPage", values: { page: "2" } },
  quote: "The fox asked the crow to sing.",
};
const inferentialAnswered: ShownQuestion = {
  ...inferential,
  options: [
    { text: "To get the cheese", mark: "right" },
    { text: "To learn a song", mark: "chosen" },
    { text: "To make a friend", mark: "none" },
  ],
  result: { message: "answerWrong", values: { answer: "To get the cheese" } },
};
const findings: readonly ShownFinding[] = [
  {
    heading: "findingMisunderstanding",
    text: "The crow did not give the cheese away. It fell when the crow opened its beak.",
    source: { message: "bookSaysPage", values: { page: "3" } },
    quote: "The cheese fell to the ground.",
  },
  {
    heading: "findingMissing",
    text: "The fox asked the crow to sing.",
    source: { message: "bookSays", values: {} },
    quote: "The fox asked the crow to sing.",
  },
];

/** A score with these parts: each a key, its points and whether the limit cut it. */
function scoreWith(...parts: readonly (readonly [string, number, boolean?])[]): ShownScore | null {
  const points = parts.reduce((sum, [, value]) => sum + value, 0);
  return scoreOf(
    { points, parts: parts.map(([key, value, limited = false]) => ({ key, points: value, limited })) },
    "en",
  );
}

const allParts = scoreWith(
  ["reading", 40],
  ["streak", 5],
  ["summary", 15],
  ["inferential_questions", 5],
  ["right_answers", 4],
);

interface BooksSampleProps {
  readonly title: string;
  readonly balance: string;
  readonly streak?: string;
}

/** A books screen with its balance and its streak above the current book. */
function BooksSample({ title, balance, streak }: BooksSampleProps): JSX.Element {
  return (
    <Window>
      <ScreenFrame title={title} primary={{ label: "Open the book", act: nothing }}>
        <BalanceBlock balance={balance} streak={streak ?? null} href="/themes" open={nothing} />
        <section class="current-book">
          <Cover url={picture} title="The Fox and the Crow" size="large" />
        </section>
      </ScreenFrame>
    </Window>
  );
}
const limitReached = scoreWith(["reading", 20, true], ["summary", 15], ["challenge", 10]);

/** The screens before the hand-in without a field and with held text, and those of the questions and findings. */
function PracticeScreens(): JSX.Element {
  return (
    <>
      <Window>
        <ScreenFrame title="Ready to hand in?" back={nothing} later={nothing} primary={{ label: "Hand in", act: nothing }}>
          <p>You read 3 pages for 20 minutes.</p>
        </ScreenFrame>
      </Window>
      <Window>
        <ScreenFrame
          title="What did you read?"
          back={nothing}
          later={nothing}
          primary={{ label: "Hand in", act: nothing, sendsFields: true }}
        >
          <TextArea label="Say in your own words what happened." value="A fox outwits a crow." onChange={nothing} />
          <p>You can also hand in without writing.</p>
        </ScreenFrame>
      </Window>
      <Window>
        <ScreenFrame title="An inferential question" back={nothing}>
          <Asked question={inferential} choose={nothing} heading="h3" />
        </ScreenFrame>
      </Window>
      <Window>
        <ScreenFrame title="An inferential question, answered" back={nothing} primary={{ label: "Next", act: nothing }}>
          <Asked question={inferentialAnswered} choose={nothing} heading="h3" />
        </ScreenFrame>
      </Window>
      <Window>
        <ScreenFrame title="The questions are over" back={nothing} primary={{ label: "Done", act: nothing }}>
          <p>You answered all the questions.</p>
          <Score score={allParts} />
          <Findings findings={findings} heading="h3" />
        </ScreenFrame>
      </Window>
      <Window>
        <ScreenFrame title="Well done!" primary={{ label: "Done", act: nothing }}>
          <Score score={allParts} />
          <p class="hint">Your reading streak: 4 days.</p>
          <p>Your summary is saved.</p>
          <div>
            <p class="hint">Your summary</p>
            <blockquote>The crow gave the fox the cheese.</blockquote>
          </div>
          <Findings findings={findings} heading="h3" />
        </ScreenFrame>
      </Window>
      <BooksSample title="Books with a streak" balance="You have 240 dog-ears." streak="Your reading streak: 4 days." />
      <BooksSample title="Books without a streak" balance="You have 240 dog-ears." />
      <BooksSample title="Books with a streak of one day" balance="You have 45 dog-ears." streak="Your reading streak: 1 day." />
    </>
  );
}

/** The book of a reading session and how long it was read, as the screens of a stopped one show them. */
function ReadBook({ moment }: { readonly moment?: string }): JSX.Element {
  return (
    <div>
      <div class="session-book">
        <Cover url={picture} title="The Fox and the Crow" />
        <p class="about">The Fox and the Crow</p>
      </div>
      {moment === undefined ? null : <p class="hint moment">{moment}</p>}
      <p class="hint">You read 3 pages for 20 minutes.</p>
    </div>
  );
}

interface SummarySampleProps {
  readonly name: string;
  readonly skippable?: boolean;
  /** Of the screen that opens again after a skip. */
  readonly moment?: string;
}

/** The summary screen: with the skip or without, before the hand-in or after it. */
function SummarySample({ name, skippable = false, moment }: SummarySampleProps): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      <ScreenFrame
        title="What did you read?"
        back={nothing}
        later={moment === undefined ? nothing : undefined}
        primary={{ label: "Hand in", act: nothing, sendsFields: true, unavailable: true }}
      >
        <ReadBook {...(moment === undefined ? {} : { moment })} />
        <TextArea
          label="Say in your own words what happened."
          hint="Who was in it? What happened?"
          hintFirst
          value=""
          onChange={nothing}
        />
        {skippable ? <Skip skip={nothing} /> : null}
      </ScreenFrame>
    </div>
  );
}

const withoutSummary = scoreWith(["reading", 20], ["streak", 5], ["right_answers", 4]);

/** The skip of a summary and the ways back to it (SCREEN-106, SCREEN-107). */
function SkipSamples(): JSX.Element {
  return (
    <>
      <SummarySample name="summary-explorer" skippable />
      <SummarySample name="summary-navigator" />
      <div class="window" data-sample="summary-starter">
        <ScreenFrame title="Ready to hand in?" back={nothing} later={nothing} primary={{ label: "Hand in", act: nothing }}>
          <ReadBook />
        </ScreenFrame>
      </div>
      <div class="window" data-sample="summary-skipped">
        <ScreenFrame title="Well done!" back={nothing} primary={{ label: "Done", act: nothing }}>
          <p class="hint">You can still write the summary until you answer a question.</p>
          <Score score={withoutSummary} />
          <div>
            <p>Your questions are ready.</p>
            <Button press={nothing}>Answer the questions</Button>
          </div>
          <ReadBook />
          <p>Your reading is saved.</p>
        </ScreenFrame>
      </div>
      <SummarySample name="summary-after-back" skippable moment="Saturday, March 14 at 4:20 PM" />
      <div class="window" data-sample="book-write-summary">
        <ScreenFrame title="The Fox and the Crow" back={nothing} primary={{ label: "Start reading", act: nothing }}>
          <div class="session-book">
            <Cover url={picture} title="The Fox and the Crow" />
            <div class="about">
              <p class="author">Aesop</p>
              <p>You are at page 41 of 120.</p>
            </div>
          </div>
          <Button press={nothing}>Answer the questions</Button>
          <WriteSummary hint="summaryStillOpen" write={nothing} />
        </ScreenFrame>
      </div>
    </>
  );
}

/** A spine in the colour of a cover, as thick as the page count tells. */
function spineOf(colour: readonly [number, number, number], pageCount: number): SpineShown {
  return { thickness: thicknessOf(pageCount), ...lookOf(colour) };
}

// Covers that are dark, mid grey and light, a title in place of one, one that is awaited, and a long title.
const spines: readonly { readonly title: string; readonly look: SpineShown }[] = [
  { title: "The Fox and the Crow", look: spineOf([20, 30, 60], 30) },
  { title: "The Tortoise and the Hare", look: spineOf([128, 128, 128], 200) },
  { title: "The Lion and the Mouse", look: spineOf([240, 230, 180], 900) },
  { title: "The Ant and the Grasshopper", look: spineOf(colourOfTitle("The Ant and the Grasshopper"), 320) },
  { title: "The Owl and the Pussycat", look: { thickness: thicknessOf(120), background: null, ink: "dark" } },
  { title: "The Town Mouse and the Country Mouse, and Other Tales of Aesop", look: spineOf([47, 93, 98], 600) },
];
const question = {
  warning: "Did you read this book to the very end?",
  confirmLabel: "Yes, I finished it",
  cancelLabel: "Not yet",
  confirm: nothing,
  cancel: nothing,
};

function goalsEditor(chosen: readonly Skill[], failure: MessageKey | null): GoalsEditor {
  return {
    chosen: signal(chosen),
    pending: signal(false),
    failure: signal(failure),
    clearFailure: nothing,
    toggle: async () => Promise.resolve(),
  };
}

const themeEditor: ThemeEditor = {
  chosen: signal(""),
  options: signal(["light", "dark"] as const),
  pending: signal(false),
  failure: signal(null),
  clearFailure: nothing,
  choose: async () => Promise.resolve(),
};

function Samples({ of, children }: { readonly of: string; readonly children: ComponentChildren }): JSX.Element {
  return (
    <div class="samples">
      <h2>{of}</h2>
      {children}
    </div>
  );
}

function Window({ children }: { readonly children: ComponentChildren }): JSX.Element {
  return <div class="window">{children}</div>;
}

function Components(): JSX.Element {
  return (
    <>
      <Samples of="Screen frame">
        <Window>
          <ScreenFrame title="A primary action" primary={{ label: "Stop reading", act: nothing }}>
            <p>What a reader reads is above the primary action.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="A way back, a way to finish later, and fields to send"
            back={nothing}
            later={nothing}
            primary={{ label: "Hand in", act: nothing, sendsFields: true }}
          >
            <TextArea label="Summary" value="A fox outwits a crow." onChange={nothing} />
            <p>The rest of a long screen scrolls behind the primary action.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame title="A primary action that waits" primary={{ label: "Signing in…", act: nothing, waiting: true }}>
            <p>The button is not available, and keeps the focus.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="A primary action that is not available"
            primary={{ label: "Hand in", act: nothing, sendsFields: true, unavailable: true }}
          >
            <TextArea label="Summary" room="35 characters too many" value="A fox outwits a crow." onChange={nothing} />
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="A warning before the primary action"
            primary={{ label: "Hand in", act: nothing, sendsFields: true }}
            warning={
              <div class="notice">
                <p>One photo is better taken again.</p>
                <Button press={nothing}>Show photos</Button>
              </div>
            }
          >
            <TextArea label="Summary" value="A fox outwits a crow." onChange={nothing} />
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="A warning with two ways to answer"
            primary={{ label: "Hand in", act: nothing, sendsFields: true }}
            warning={
              <div class="notice">
                <p>Page 13 seems to be missing.</p>
                <Button press={nothing}>Show photos</Button>
                <Button press={nothing}>It's fine like this</Button>
              </div>
            }
          >
            <TextArea label="Summary" value="A fox outwits a crow." onChange={nothing} />
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="A warning with two sentences"
            primary={{ label: "Hand in", act: nothing, sendsFields: true }}
            warning={
              <div class="notice">
                <p>One photo is better taken again.</p>
                <p>Page 13 seems to be missing.</p>
                <Button press={nothing}>Show photos</Button>
              </div>
            }
          >
            <TextArea label="Summary" value="A fox outwits a crow." onChange={nothing} />
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame title="No primary action">
            <p>Every other button is a quiet button or a text button.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame
            title="The three ways at the top"
            back={nothing}
            readOn={nothing}
            later={nothing}
            primary={{ label: "Hand in", act: nothing }}
          >
            <p>The row wraps where it is narrower than the three.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame title="An unfinished reading session">
            <section class="part">
              <h3>Go on reading?</h3>
              <ul class="unsaved-sessions">
                <li class="unsaved-session">
                  <div>
                    <p>Started on Saturday, March 14 at 4:00 PM.</p>
                    <p class="hint">You read for 20 minutes.</p>
                  </div>
                  <div class="choices">
                    <Button>Read on</Button>
                  </div>
                </li>
              </ul>
            </section>
          </ScreenFrame>
        </Window>
        <PracticeScreens />
        <SkipSamples />
        <WordScreens />
        <ProgressScreens />
        <HouseholdSamples />
        <ChallengeScreens />
        <CelebrationSamples />
      </Samples>
      <Samples of="Screen frame, dark">
        <Window>
          <ScreenFrame title="A screen that keeps the dark theme" theme="dark" primary={{ label: "Stop reading", act: nothing }}>
            <p>The reading screen is dark whatever the device prefers.</p>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame title="You are reading" theme="dark" primary={{ label: "Stop reading", act: nothing }}>
            <div class="timer">
              <Figure value="10:00" />
              <p class="hint">Put your phone down. The time keeps counting.</p>
              <Button>Pause</Button>
            </div>
          </ScreenFrame>
        </Window>
        <Window>
          <ScreenFrame title="Paused" theme="dark" later={nothing} primary={{ label: "Read on", act: nothing }}>
            <div class="timer">
              <Figure value="10:00" />
              <p class="hint">The time stands still until you read on.</p>
              <Button>Stop reading</Button>
            </div>
          </ScreenFrame>
        </Window>
      </Samples>
      <Samples of="Button">
        <Button variant="primary">Primary</Button>
        <Button variant="primary" waiting>
          Primary, waiting
        </Button>
        <div class="row">
          <Button>Quiet</Button>
          <Button waiting>Quiet, waiting</Button>
        </div>
        <div class="row">
          <Button variant="text">Text</Button>
          <Button variant="text" waiting>
            Text, waiting
          </Button>
        </div>
      </Samples>
      <Samples of="Link">
        <div class="row">
          <Link href="/books/find" open={nothing}>
            <Icon name="add" />
            Quiet link
          </Link>
          <Link variant="text" href="/books/new" open={nothing}>
            Text link
          </Link>
          <Link variant="account" href="/account" name="The account" open={nothing}>
            <span aria-hidden="true">B</span>
          </Link>
        </div>
      </Samples>
      <Samples of="Fields">
        <TextField label="Text field" value="" onChange={nothing} />
        <TextField label="Text field with a hint" hint="The hint describes the field." value="A value" onChange={nothing} />
        <DateField label="Date field" value="2018-03-14" onChange={nothing} />
        <SelectField label="Select field" value="en" options={languages} onChange={nothing} />
        <TextArea label="Text area" value="A fox outwits a crow." onChange={nothing} />
        <TextArea label="Text area near its limit" room="120 characters left" value="A fox outwits a crow." onChange={nothing} />
      </Samples>
      <Samples of="Settings">
        <CheckField label="Chosen" checked onToggle={nothing} />
        <CheckField label="Not chosen" checked={false} onToggle={nothing} />
        <Goals editor={goalsEditor([], null)} />
        <Goals editor={goalsEditor(["vocabulary", "reading_speed"], null)} />
        <Goals editor={goalsEditor(["comprehension"], "rejectionGoalsEmpty")} />
        <Theme editor={themeEditor} />
        <ThemeSamples />
        <div data-sample="reader-account">
          <AccountNotes forReader days={7} />
        </div>
        <div data-sample="kept-photos">
          <KeptPhotosNote days={7} />
          <KeptPhotosNote days={1} />
        </div>
        <Window>
          <OnboardingStep
            question="What do you want to get better at?"
            number={4}
            count={4}
            back={nothing}
            action={{ label: "Done", act: nothing, unavailable: true }}
            later={nothing}
          >
            <Goals editor={goalsEditor([], "tryAgainLater")} />
          </OnboardingStep>
        </Window>
      </Samples>
      <Samples of="Notices">
        <Status message="unsentUnreachable" />
        <Status message="unsentFailed" />
        <Status message="booksOffline" />
        <Button variant="text" press={nothing}>
          Send now
        </Button>
        <Alert message="tryAgainLater" />
        <AlertToDismiss message="rejectionSummaryTooLong" dismiss={nothing} />
      </Samples>
      <Samples of="Figure">
        <Figure value="1:47:08" />
      </Samples>
      <Samples of="Score">
        <Score score={allParts} />
        <Score score={limitReached} />
        <Score score={scoreWith(["reading", 0])} />
        <Score score={scoreWith(["summary", 1])} />
        <div class="options">
          <Button press={nothing}>A fox</Button>
          <Button unavailable press={nothing}>
            A crow
            <span class="hint">right answer</span>
          </Button>
        </div>
      </Samples>
      <Samples of="Cover">
        {/* A transform makes the frame the containing block of the fixed dialog. */}
        <div style="position: relative; height: 24rem; overflow: hidden; transform: translateZ(0)">
          <CoverView url={picture} title="The Fox and the Crow" close={nothing} modal={false} />
        </div>
        <div class="book">
          <Cover url={picture} />
          <span class="about">
            <span>The Fox and the Crow</span>
            <span class="author">Aesop</span>
          </span>
          <Button>Start reading</Button>
        </div>
        <div class="session-book">
          <Cover url={picture} title="The Fox and the Crow" />
          <Cover url={null} title="The Fox and the Crow" />
          <Cover url={brokenPicture} title="The Fox and the Crow" />
        </div>
        <div class="current-book" aria-hidden="true">
          <Cover url={null} size="large" />
        </div>
        <div class="current-book">
          <Cover url={picture} title="The Fox and the Crow" size="large" />
          <Cover url={null} title="The Fox and the Crow" size="large" />
          <Cover url={brokenPicture} title="The Fox and the Crow" size="large" />
        </div>
      </Samples>
      <Samples of="Bookshelf">
        <section class="shelf">
          <ul class="spines">
            {spines.map(({ title, look }) => (
              <li key={title}>
                <Button variant="spine" name={`Choose ${title}`} press={nothing}>
                  <Spine title={title} look={look} />
                </Button>
              </li>
            ))}
            <li>
              <Button variant="spine" name="Choose Aesop, with an unfinished reading session" press={nothing}>
                <Spine title="Aesop" look={spineOf([47, 93, 98], 200)} marked />
              </Button>
            </li>
            <li>
              <Link variant="tile" name="Add a book" href="/books/find" open={nothing}>
                <Icon name="add" />
              </Link>
            </li>
          </ul>
        </section>
        <section class="shelf">
          <ul class="finished-books">
            <li>
              <Button variant="spine" name="Choose The Fox and the Crow" press={nothing}>
                <Spine title="The Fox and the Crow" look={spineOf([143, 29, 29], 120)} />
              </Button>
              <Statistics statistics={finishedStatistics} />
            </li>
            <li>
              <Button variant="spine" name="Choose The Lighthouse Cat" press={nothing}>
                <Spine title="The Lighthouse Cat" look={spineOf([231, 227, 218], 48)} />
              </Button>
            </li>
          </ul>
        </section>
      </Samples>
      <Samples of="The last reading session of a book">
        <p>You are at page 41 of 120.</p>
        <section>
          <h3>Last time</h3>
          <p class="hint">Saturday, March 14 at 4:00 PM</p>
          <p class="hint">You read for 20 minutes.</p>
          <Button variant="text" press={nothing}>
            Change
          </Button>
          <p>A fox saw a crow with a piece of cheese. The fox asked the crow to sing.</p>
        </section>
        <section>
          <h3>Last time</h3>
          <p class="hint">Saturday, March 14 at 4:00 PM</p>
          <p class="hint">You read for 20 minutes.</p>
          <Button variant="text" press={nothing}>
            Change
          </Button>
          <Status message="retellingAwaited" />
        </section>
        <p>
          The timer ran for 1 hour and 40 minutes. That is long for these pages. Did you read for about 20 minutes?
        </p>
        <div class="row">
          <Button press={nothing}>Yes, 20 minutes</Button>
          <Button press={nothing}>Change the time</Button>
          <Button press={nothing}>The timer is right</Button>
        </div>
      </Samples>
      <Samples of="Photos of pages">
        <ScanSamples />
        <ReadingCameraSamples />
        {/* A transform makes the frame the containing block of the fixed dialog. */}
        <div style="position: relative; height: 24rem; overflow: hidden; transform: translateZ(0)">
          <dialog class="cover-view page-view" aria-label="Photo 2" open>
            <img src={picture} alt="" />
            <p>Page 42–43.</p>
            <p>214 words.</p>
            <div class="page-actions">
              <Button press={nothing}>Remove</Button>
              <Button press={nothing}>Close</Button>
            </div>
          </dialog>
        </div>
        <p class="hint">
          You read <span class="dots" /> pages for 20 minutes.
        </p>
        <ol class="page-strip">
          <li>
            <button type="button" class="page-thumb" aria-label="Photo 1: reading…">
              <img src={picture} alt="" />
              <BeingRead label="Reading…" />
            </button>
          </li>
          <li>
            <button type="button" class="page-thumb" aria-label="Photo 2: Page 42–43. 214 words.">
              <img src={picture} alt="" />
              <span class="page-tag">p. 42–43</span>
            </button>
          </li>
          <li>
            <button type="button" class="page-thumb alert" aria-label="Photo 3: no page to read">
              <img src={picture} alt="" />
              <span class="page-tag">!</span>
            </button>
          </li>
          <li>
            <button
              type="button"
              class="page-thumb"
              aria-label="Photo 4: Page 44. 98 words. A part of the page is missing."
            >
              <img src={picture} alt="" />
              <span class="page-tag">
                <Icon name="again" />
                Again?
              </span>
            </button>
          </li>
        </ol>
        <ol class="page-strip" aria-label="Photos with a gap">
          <li>
            <button type="button" class="page-thumb gap" aria-label="Page 13 seems to be missing.">
              <span class="gap-mark">?</span>
              <span class="page-tag">13</span>
            </button>
          </li>
          <li>
            <button type="button" class="page-thumb gap" aria-label="A page between 11 and 14 seems to be missing.">
              <span class="gap-mark">?</span>
            </button>
          </li>
          <li>
            <button type="button" class="page-thumb gap" aria-label="A page seems to be missing between two photos.">
              <span class="gap-mark">?</span>
            </button>
          </li>
        </ol>
        <ol class="page-strip" aria-label="Photos that are not used">
          <li>
            <button type="button" class="page-thumb" aria-label="Photo 5: Page 44. Not used. You have a better photo of this.">
              <img src={picture} alt="" />
              <span class="page-tag">Not used</span>
            </button>
          </li>
        </ol>
        <div style="position: relative; height: 30rem; overflow: hidden; transform: translateZ(0)">
          <dialog class="cover-view page-view" aria-label="Photo 4" open>
            <img src={picture} alt="" />
            <p>Page 44.</p>
            <p>98 words.</p>
            <p>A part of the page is missing.</p>
            <div class="page-actions">
              <Button press={nothing}>Take it again</Button>
              <Button press={nothing}>It's fine like this</Button>
            </div>
            <div class="page-actions">
              <Button press={nothing}>Remove</Button>
              <Button press={nothing}>Close</Button>
            </div>
          </dialog>
        </div>
        <ol class="page-photos">
          <li class="page-photo alert">
            <p>Photo 3: no page to read</p>
            <Button press={nothing}>Send again</Button>
            <Button variant="text" press={nothing}>
              Remove
            </Button>
          </li>
        </ol>
      </Samples>
      <Samples of="Statistics">
        <Statistics statistics={statistics.slice(0, 1)} />
        <Statistics statistics={statistics.slice(0, 2)} />
        <Statistics statistics={statistics} />
      </Samples>
      <Samples of="Graphs">
        <GraphSamples />
      </Samples>
      <Samples of="Actions at the end">
        <EndActions>
          <AskFirst label="I finished this book" asked={false} ask={nothing} {...question} />
          <AskFirst label="Delete this book" asked={false} ask={nothing} {...question} />
        </EndActions>
      </Samples>
      <Samples of="An action that asks first">
        <AskFirst label="I finished this book" asked={false} ask={nothing} {...question} />
        <AskFirst label="I finished this book" asked ask={nothing} {...question} />
      </Samples>
      <Samples of="Mark">
        <p class="app-name">
          <Mark />
          Dogear
        </p>
        <img src="/icon.svg" alt="" width="96" height="96" />
      </Samples>
    </>
  );
}

interface GalleryProps {
  /** The themes to show the components in, one section each. */
  readonly themes?: readonly ThemeName[];
}

export function Gallery({ themes: shown = ["light", "dark"] }: GalleryProps): JSX.Element {
  const title = useRef<HTMLHeadingElement>(null);
  // Each sample of a screen takes the focus, and the page would scroll to the last one.
  useLayoutEffect(() => title.current?.focus(), []);
  return (
    <div class="gallery">
      <h1 ref={title} tabIndex={-1}>
        Gallery
      </h1>
      <p class="row">
        <a href="/gallery">light and dark</a>
        {themes.map(({ value }) => (
          <a key={value} href={`/gallery?theme=${value}`}>
            {value}
          </a>
        ))}
      </p>
      <div class="themes">
        {shown.map((theme) => (
          <section key={theme} data-theme={theme} aria-label={`The ${theme} theme`}>
            <Components />
          </section>
        ))}
      </div>
    </div>
  );
}
