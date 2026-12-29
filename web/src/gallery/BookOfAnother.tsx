// The books screen and the book screen of a parent who looks at a book of a reader, from the parts of those screens.
import type { ComponentChildren, JSX } from "preact";

import { AskFirst } from "../components/AskFirst";
import { AddAsOwn, WhoseBook } from "../components/BookOfAnother";
import { Button } from "../components/ui/Button";
import { Cover } from "../components/ui/Cover";
import { EndActions } from "../components/ui/EndActions";
import { ScreenFrame } from "../components/ui/ScreenFrame";

const nothing = (): void => undefined;
const TITLE = "The Town Mouse and the Country Mouse";

interface BookSampleProps {
  readonly name: string;
  readonly names: readonly string[];
  readonly children?: ComponentChildren;
  readonly primary?: { readonly label: string; readonly act: () => void };
}

/** The book screen: the book, whose it is, and the way to make it one's own. */
function BookSample({ name, names, primary, children }: BookSampleProps): JSX.Element {
  return (
    <div class="window" data-sample={name}>
      <ScreenFrame title={TITLE} back={nothing} primary={primary}>
        <div class="session-book">
          <Cover url={null} title={TITLE} />
          <div class="about">
            <p class="author">Aesop</p>
            <WhoseBook names={names} />
          </div>
        </div>
        {children}
        <AddAsOwn add={nothing} />
        <EndActions>
          <AskFirst
            label="Delete this book"
            asked={false}
            ask={nothing}
            warning="Delete this book?"
            confirmLabel="Yes, delete it"
            cancelLabel="Keep it"
            confirm={nothing}
            cancel={nothing}
          />
        </EndActions>
      </ScreenFrame>
    </div>
  );
}

/** The unfinished reading session that the parent started while the book was theirs. */
function Unfinished(): JSX.Element {
  return (
    <section class="part">
      {/* Looks as on the book screen, and stands below the group heading in the outline of the gallery. */}
      <h2 aria-level={3}>Go on reading?</h2>
      <p>You did not finish a reading session.</p>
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
      <div class="choices">
        <Button variant="text" press={nothing}>
          Discard
        </Button>
      </div>
    </section>
  );
}

export function BookOfAnotherSamples(): JSX.Element {
  return (
    <>
      <div class="window" data-sample="book-of-another-books">
        <ScreenFrame title="Books of a reader" primary={{ label: "Open the book", act: nothing }}>
          <section class="current-book">
            <Cover url={null} title={TITLE} size="large" />
            <h2 aria-level={3}>{TITLE}</h2>
            <p class="author">Aesop</p>
            <WhoseBook names={["Bookworm"]} />
          </section>
        </ScreenFrame>
      </div>
      <BookSample name="book-of-another-book" names={["Bookworm"]} />
      <BookSample name="book-of-another-unfinished" names={["Bookworm"]} primary={{ label: "Go on", act: nothing }}>
        <Unfinished />
      </BookSample>
      <BookSample name="book-of-another-two" names={["Bartholomew-Maximilian the Bookworm", "Owl"]} />
      <BookSample name="book-of-another-nobody" names={[]} />
    </>
  );
}
