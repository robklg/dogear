import type { ComponentChildren, JSX } from "preact";
import { useId } from "preact/hooks";

import type { Logic, UnfinishedSession } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { AskFirst } from "./AskFirst";
import { isOwnCurrent } from "./BookOfAnother";
import { Button } from "./ui/Button";
import { focusScreenHeading } from "./ui/ScreenFrame";

/** Go on with an unfinished reading session. */
export function goOn(logic: Logic, session: UnfinishedSession): () => void {
  return () => {
    changeScreen(() => {
      logic.unfinished.goOn(session.id);
    });
  };
}

interface ItemProps {
  readonly logic: Logic;
  readonly session: UnfinishedSession;
  /** Whether it is the only one, so the primary action of the screen goes on with it. */
  readonly only: boolean;
}

/**
 * The ways on with one of them: "Go on" where the screen has no primary action for it, and "Read on" where its
 * timer stands.
 */
function WaysOn({ logic, session, only, describedBy }: ItemProps & { readonly describedBy: string }): JSX.Element | null {
  const text = messages.value;
  if (only && !session.canReadOn) {
    return null;
  }
  return (
    <div class="choices">
      {only ? null : (
        <Button describedBy={describedBy} press={goOn(logic, session)}>
          {text.goOnAction}
        </Button>
      )}
      <ReadOn logic={logic} session={session} describedBy={describedBy} />
    </div>
  );
}

type ReadOnProps = Pick<ItemProps, "logic" | "session"> & { readonly describedBy: string };

function ReadOn({ logic, session, describedBy }: ReadOnProps): JSX.Element | null {
  return session.canReadOn ? (
    <Button
      describedBy={describedBy}
      press={() => {
        changeScreen(() => {
          logic.unfinished.readOn(session.id);
        });
      }}
    >
      {messages.value.readOnAction}
    </Button>
  ) : null;
}

function Item({ logic, session, only }: ItemProps): JSX.Element {
  const text = messages.value;
  const id = useId();
  const { startedAt, readFor, text: written, isElsewhere } = session;
  return (
    <li class="unsaved-session">
      <div id={id}>
        <p>{fill(text.unfinishedStarted, { moment: startedAt })}</p>
        <p class="hint">{fill(text[readFor.message], readFor.values)}</p>
      </div>
      {written === "" ? null : <blockquote>{written}</blockquote>}
      {isElsewhere ? <p class="hint">{text.unfinishedElsewhere}</p> : null}
      <WaysOn logic={logic} session={session} only={only} describedBy={id} />
    </li>
  );
}

/** Start a new reading session of the book, after a warning that this deletes the unfinished ones. */
function StartAgain({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { unfinished } = logic;
  const { message, values } = unfinished.question.value;
  return (
    <AskFirst
      label={text.startAgainAction}
      asked={unfinished.asked.value}
      ask={unfinished.ask}
      warning={fill(text[message], values)}
      confirmLabel={text[unfinished.confirmation.value]}
      cancelLabel={text.discardCancel}
      confirm={() => {
        changeScreen(unfinished.startAgain);
      }}
      cancel={unfinished.cancel}
    />
  );
}

/** In a book of another account no new one starts: discard the unfinished ones, after the same warning. */
function Discard({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { unfinished } = logic;
  const { message, values } = unfinished.question.value;
  return (
    <AskFirst
      label={text.discardAction}
      asked={unfinished.asked.value}
      ask={unfinished.ask}
      warning={fill(text[message], values)}
      confirmLabel={text[unfinished.discardConfirmation.value]}
      cancelLabel={text.discardCancel}
      confirm={() => {
        unfinished.discard();
        focusScreenHeading();
      }}
      cancel={unfinished.cancel}
    />
  );
}

interface UnfinishedProps {
  readonly logic: Logic;
  /**
   * What a person should know before they start a new one. It shows above that action while there are
   * several: with one, the screen has a primary action and shows it there.
   */
  readonly beforeStart?: ComponentChildren;
}

/** The unfinished reading sessions of the current book: go on with one, start again, or discard them. */
export function UnfinishedSessions({ logic, beforeStart }: UnfinishedProps): JSX.Element | null {
  const text = messages.value;
  const id = useId();
  const { sessions, only, told } = logic.unfinished;
  const { message, values } = told.value;
  return sessions.value.length === 0 ? null : (
    <section class="part" aria-labelledby={id}>
      <h2 id={id}>{text.unfinishedTitle}</h2>
      <p>{fill(text[message], values)}</p>
      <ul class="unsaved-sessions">
        {sessions.value.map((session) => (
          <Item key={session.id} logic={logic} session={session} only={only.value !== null} />
        ))}
      </ul>
      {only.value === null ? beforeStart : null}
      {isOwnCurrent(logic) ? <StartAgain logic={logic} /> : <Discard logic={logic} />}
    </section>
  );
}
