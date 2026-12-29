import type { JSX } from "preact";
import { useId } from "preact/hooks";

import type { Logic, UnsavedSession } from "../logic";
import { fill, messages } from "../messages";
import { Question } from "./Question";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { focusScreenHeading } from "./ui/ScreenFrame";

interface ItemProps {
  readonly logic: Logic;
  readonly session: UnsavedSession;
}

function Choices({ logic, session, describedBy }: ItemProps & { readonly describedBy: string }): JSX.Element {
  const text = messages.value;
  const { unsaved } = logic;
  return (
    <>
      {session.canChange ? (
        <Button
          describedBy={describedBy}
          press={() => {
            unsaved.change(session.id);
          }}
        >
          {text.changeSummaryAction}
        </Button>
      ) : null}
      {session.canTryAgain ? (
        <Button
          describedBy={describedBy}
          press={() => {
            unsaved.tryAgain(session.id);
            focusScreenHeading();
          }}
        >
          {text.tryAgainAction}
        </Button>
      ) : null}
      <Button
        variant="text"
        describedBy={describedBy}
        press={() => {
          unsaved.ask(session.id);
        }}
      >
        {text.discardAction}
      </Button>
    </>
  );
}

/** What the reader decides on a reading session that they may give up. */
function Decision({ logic, session, describedBy }: ItemProps & { readonly describedBy: string }): JSX.Element {
  const text = messages.value;
  return (
    <div class="choices">
      {logic.unsaved.asked.value === session.id ? (
        <Question
          warning={text.discardQuestion}
          confirmLabel={text.discardConfirm}
          cancelLabel={text.discardCancel}
          confirm={logic.unsaved.discard}
          cancel={logic.unsaved.cancel}
        />
      ) : (
        <Choices logic={logic} session={session} describedBy={describedBy} />
      )}
    </div>
  );
}

function Item({ logic, session }: ItemProps): JSX.Element {
  const text = messages.value;
  const id = useId();
  const { title, cover, readFor, summary, reason, canDiscard } = session;
  return (
    <li class="unsaved-session">
      <div class="session-book">
        <Cover url={cover} title={title} />
        <p class="about">{title}</p>
      </div>
      <div id={id}>
        {readFor === null ? null : <p class="hint">{fill(text[readFor.message], readFor.values)}</p>}
        <p>{text[reason]}</p>
      </div>
      {summary === "" ? null : <blockquote>{summary}</blockquote>}
      {canDiscard ? <Decision logic={logic} session={session} describedBy={id} /> : null}
    </li>
  );
}

/** The reading sessions that the core server has not saved, so that a reader does not take one for lost. */
export function UnsavedSessions({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const sessions = logic.unsaved.sessions.value;
  const id = useId();
  return sessions.length === 0 ? null : (
    <section class="shelf" aria-labelledby={id}>
      <h2 id={id}>{messages.value.unsavedTitle}</h2>
      <ul class="unsaved-sessions">
        {sessions.map((session) => (
          <Item key={session.id} logic={logic} session={session} />
        ))}
      </ul>
    </section>
  );
}
