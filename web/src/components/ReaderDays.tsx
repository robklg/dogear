import type { JSX } from "preact";

import type { Earlier, ShownDay, ShownDays, ShownSession } from "../logic";
import { messages, type MessageKey } from "../messages";
import { Button } from "./ui/Button";
import { Statistics } from "./ui/Statistics";

function Session({ session }: { readonly session: ShownSession }): JSX.Element {
  const { title, start, unfinished, statistics } = session;
  return (
    <li>
      {title === null ? null : <p class="about">{title}</p>}
      <p class="hint">{start}</p>
      {unfinished ? <p class="hint">{messages.value.readerSessionUnfinished}</p> : null}
      <Statistics statistics={statistics} />
    </li>
  );
}

/** The level of the headings of the parts: one lower where a page holds several screens, as the gallery does. */
type Level = 2 | 3;

function Day({ day, level }: { readonly day: ShownDay; readonly level: Level }): JSX.Element {
  const Heading = level === 2 ? "h3" : "h4";
  return (
    <div class="day">
      <Heading class="day-name">{day.name}</Heading>
      <ul>
        {day.sessions.map((session) => (
          <Session key={session.id} session={session} />
        ))}
      </ul>
    </div>
  );
}

interface EarlierProps {
  readonly earlier: Earlier;
  readonly showEarlier: () => void;
}

/** The button that shows earlier days, while there are any. */
function EarlierDays({ earlier, showEarlier }: EarlierProps): JSX.Element | null {
  return earlier === "none" ? null : (
    <Button press={showEarlier} waiting={earlier === "awaited"}>
      {messages.value.readerEarlierAction}
    </Button>
  );
}

interface ReaderDaysProps extends EarlierProps {
  readonly heading: MessageKey;
  /** What stands in place of the days where there is none to show. */
  readonly none: MessageKey;
  /** Whether that is also said where there is no reading session at all, where no other line says so. */
  readonly tellsNoneAtAll?: boolean;
  /** Null while there is no answer. */
  readonly shown: ShownDays | null;
  readonly level?: Level;
}

/** The days to show, an empty list where the part says that there are none, or null where it says nothing. */
function daysOf(shown: ShownDays | null, tellsNoneAtAll: boolean): readonly ShownDay[] | null {
  if (shown === null) {
    return null;
  }
  const withoutAny = tellsNoneAtAll ? [] : null;
  return shown.kind === "days" ? shown.days : withoutAny;
}

/** Reading sessions by day, the newest first. It takes shown data, so the gallery draws it without a core server. */
export function ReaderDays(props: ReaderDaysProps): JSX.Element | null {
  const { heading, none, level = 2 } = props;
  const days = daysOf(props.shown, props.tellsNoneAtAll === true);
  if (days === null) {
    return null;
  }
  const text = messages.value;
  const Heading = `h${String(level) as "2" | "3"}` as const;
  return (
    <section class="part reader-days">
      <Heading class="part-title">{text[heading]}</Heading>
      {days.length === 0 ? <p>{text[none]}</p> : null}
      {days.map((day) => (
        <Day key={day.day} day={day} level={level} />
      ))}
      <EarlierDays earlier={props.earlier} showEarlier={props.showEarlier} />
    </section>
  );
}
