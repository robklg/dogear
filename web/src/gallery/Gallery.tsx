// Every component in every state, for a person who builds a screen. The
// development app shows it at /gallery, and a build leaves it out.
import type { ComponentChildren, JSX } from "preact";
import { useLayoutEffect, useRef } from "preact/hooks";

import { AskFirst } from "../components/AskFirst";
import { CoverView } from "../components/CoverView";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { EndActions } from "../components/ui/EndActions";
import { DateField, SelectField, TextArea, TextField } from "../components/ui/Field";
import { Figure } from "../components/ui/Figure";
import { Icon } from "../components/ui/Icon";
import { Link } from "../components/ui/Link";
import { Mark } from "../components/ui/Mark";
import { Alert, AlertToDismiss, Status } from "../components/ui/Notice";
import { Score } from "../components/ui/Score";
import { ScreenFrame } from "../components/ui/ScreenFrame";
import { Statistics } from "../components/ui/Statistics";
import { bookStatistics, statisticsOf } from "../logic";
import "./gallery.css";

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
    { key: "stars", value: 54 },
  ],
  bookStatistics,
  "en",
);
const question = {
  warning: "Did you read this book to the very end?",
  confirmLabel: "Yes, I finished it",
  cancelLabel: "Not yet",
  confirm: nothing,
  cancel: nothing,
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
      </Samples>
      <Samples of="Screen frame, dark">
        <Window>
          <ScreenFrame title="A screen that keeps the dark theme" theme="dark" primary={{ label: "Stop reading", act: nothing }}>
            <p>The reading screen is dark whatever the device prefers.</p>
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
        <Score line={{ message: "scoreStars", values: { count: "6" } }} />
        <Score line={{ message: "scorePoints", values: { count: "40" } }} />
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
        <ul class="grid">
          <li>
            <Button variant="tile" name="Choose The Fox and the Crow" press={nothing}>
              <Cover url={null} title="The Fox and the Crow" size="tile" />
            </Button>
          </li>
          <li>
            <Button variant="tile" name="Choose The Lighthouse Cat" press={nothing}>
              <Cover url={picture} title="The Lighthouse Cat" size="tile" />
            </Button>
          </li>
          <li>
            <Button variant="tile" name="Choose The Owl and the Pussycat" press={nothing}>
              <Cover url={brokenPicture} title="The Owl and the Pussycat" size="tile" />
            </Button>
          </li>
          <li>
            <Button
              variant="tile"
              name="Choose The Lighthouse Cat, with an unfinished reading session"
              press={nothing}
            >
              <Cover url={picture} title="The Lighthouse Cat" size="tile" />
              <span class="unfinished-mark" />
            </Button>
          </li>
          <li>
            <Link variant="tile" name="Add a book" href="/books/find" open={nothing}>
              <Icon name="add" />
            </Link>
          </li>
        </ul>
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
        <div style="position: relative; display: flex; height: 16rem">
          <div class="viewfinder" style="flex: 1">
            <p class="viewfinder-note">Photograph each page you read.</p>
          </div>
        </div>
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
              <span class="spinner" />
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
            <button type="button" class="page-thumb" aria-label="Photo 5: Page 44. You have a better photo of this.">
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

export function Gallery(): JSX.Element {
  const title = useRef<HTMLHeadingElement>(null);
  // Each sample of a screen takes the focus, and the page would scroll to the last one.
  useLayoutEffect(() => title.current?.focus(), []);
  return (
    <div class="gallery">
      <h1 ref={title} tabIndex={-1}>
        Gallery
      </h1>
      <div class="themes">
        <section data-theme="light" aria-label="The light theme">
          <Components />
        </section>
        <section data-theme="dark" aria-label="The dark theme">
          <Components />
        </section>
      </div>
    </div>
  );
}
