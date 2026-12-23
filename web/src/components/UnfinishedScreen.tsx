import type { JSX } from "preact";
import { useId } from "preact/hooks";

import type { Logic, UnfinishedSession } from "../logic";
import { fill, messages } from "../messages";
import { changeScreen } from "../motion";
import { Question } from "./Question";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { ScreenFrame } from "./ui/ScreenFrame";

function goOn(logic: Logic, session: UnfinishedSession): () => void {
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
      {only ? null : (
        <div class="choices">
          <Button describedBy={id} press={goOn(logic, session)}>
            {text.goOnAction}
          </Button>
        </div>
      )}
    </li>
  );
}

/** Start a new reading session of the book, after a warning that this deletes the unfinished ones. */
function StartAgain({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { unfinished } = logic;
  const { message, values } = unfinished.question.value;
  return (
    <div class="choices">
      {unfinished.asked.value ? (
        <Question
          warning={fill(text[message], values)}
          confirmLabel={text[unfinished.confirmation.value]}
          cancelLabel={text.discardCancel}
          confirm={() => {
            changeScreen(unfinished.startAgain);
          }}
          cancel={unfinished.cancel}
        />
      ) : (
        <Button press={unfinished.ask}>{text.startAgainAction}</Button>
      )}
    </div>
  );
}

function CurrentBook({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const book = logic.books.current.value;
  return book === null ? null : (
    <div class="session-book">
      <Cover url={logic.books.coverOf(book.id)} title={book.title} />
      <p class="about">{book.title}</p>
    </div>
  );
}

/** The unfinished reading sessions of the current book: go on with one, or start again. */
export function UnfinishedScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { unfinished, navigation } = logic;
  const only = unfinished.only.value;
  const { message, values } = unfinished.told.value;
  return (
    <ScreenFrame
      title={text.unfinishedTitle}
      back={navigation.back}
      primary={only === null ? undefined : { label: text.goOnAction, act: goOn(logic, only) }}
    >
      <CurrentBook logic={logic} />
      <p>{fill(text[message], values)}</p>
      <ul class="unsaved-sessions">
        {unfinished.sessions.value.map((session) => (
          <Item key={session.id} logic={logic} session={session} only={only !== null} />
        ))}
      </ul>
      <StartAgain logic={logic} />
    </ScreenFrame>
  );
}
