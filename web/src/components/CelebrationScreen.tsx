import type { JSX } from "preact";

import type { Logic, ShownCelebration } from "../logic";
import { fill, messages } from "../messages";
import { Cover } from "./ui/Cover";
import { FoldedCorners } from "./ui/FoldedCorners";
import { Status } from "./ui/Notice";
import { ScreenFrame } from "./ui/ScreenFrame";
import { Statistics } from "./ui/Statistics";

/** The level of the headings below that of the screen. The gallery shows the screen one level deeper. */
type Heading = "h2" | "h3";

interface PartProps {
  readonly shown: ShownCelebration;
  readonly heading: Heading;
}

/** The numbers of the reading, or that they come. Without a reading session there is neither. */
function Read({ shown, heading: Heading }: PartProps): JSX.Element {
  const hasNumbers = shown.statistics.length > 0;
  return (
    <section class={hasNumbers ? "part" : undefined}>
      {hasNumbers ? <Heading>{messages.value.celebrationRead}</Heading> : null}
      <Status message={shown.notice} />
      {hasNumbers ? <Statistics statistics={shown.statistics} /> : null}
    </section>
  );
}

function Practised({ shown, heading: Heading }: PartProps): JSX.Element | null {
  const text = messages.value;
  return shown.lines.length === 0 ? null : (
    <section class="part">
      <Heading>{text.celebrationGoals}</Heading>
      {shown.lines.map(({ message, values }) => (
        <p key={message}>{fill(text[message], values)}</p>
      ))}
    </section>
  );
}

interface CelebrationProps {
  readonly shown: ShownCelebration;
  readonly done: () => void;
  readonly back: () => void;
  readonly heading?: Heading;
}

/** The celebration of a finished book (SCREEN-087 to SCREEN-089, SCREEN-091). */
export function Celebration({ shown, done, back, heading = "h2" }: CelebrationProps): JSX.Element {
  const text = messages.value;
  const Heading = heading;
  return (
    <ScreenFrame title={text.bookFinished} back={back} primary={{ label: text.doneAction, act: done }}>
      <div class="celebration">
        <FoldedCorners moves={shown.isNew}>
          {/* The title stands below as text, so the cover needs none for who cannot see it. */}
          <Cover url={shown.cover} title={shown.title} size="large" bookId={shown.bookId} />
        </FoldedCorners>
        <Heading class="celebrated-title">{shown.title}</Heading>
      </div>
      <Read shown={shown} heading={heading} />
      <Practised shown={shown} heading={heading} />
    </ScreenFrame>
  );
}

export function CelebrationScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const { celebration, navigation } = logic;
  const shown = celebration.shown.value;
  // Without a book the route leads to the screen before it, so this is only between two screens.
  return shown === null ? (
    <ScreenFrame title={messages.value.bookFinished} back={navigation.back}>
      {null}
    </ScreenFrame>
  ) : (
    <Celebration shown={shown} done={celebration.done} back={navigation.back} />
  );
}
