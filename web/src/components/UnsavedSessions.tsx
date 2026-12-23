import type { JSX } from "preact";
import { useId, useLayoutEffect, useRef } from "preact/hooks";

import type { Logic, UnsavedSession } from "../logic";
import { fill, messages } from "../messages";
import { Button } from "./ui/Button";
import { Cover } from "./ui/Cover";
import { focusScreenHeading } from "./ui/ScreenFrame";

interface ItemProps {
  readonly logic: Logic;
  readonly session: UnsavedSession;
}

/** The warning takes the focus, because the button that asked for it leaves the page. */
function Question({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const question = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    question.current?.focus();
  }, []);
  // The answers leave the page with the warning, and the focus would fall to the body.
  function answer(give: () => void): () => void {
    return () => {
      give();
      focusScreenHeading();
    };
  }
  return (
    <>
      <p ref={question} tabIndex={-1}>
        {text.discardQuestion}
      </p>
      <Button press={answer(logic.unsaved.discard)}>{text.discardConfirm}</Button>
      <Button variant="text" press={answer(logic.unsaved.cancel)}>
        {text.discardCancel}
      </Button>
    </>
  );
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
      ) : (
        <Button
          describedBy={describedBy}
          press={() => {
            unsaved.tryAgain(session.id);
            focusScreenHeading();
          }}
        >
          {text.tryAgainAction}
        </Button>
      )}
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

/** What the reader decides on a refused reading session. */
function Decision({ logic, session, describedBy }: ItemProps & { readonly describedBy: string }): JSX.Element {
  return (
    <div class="choices">
      {logic.unsaved.asked.value === session.id ? (
        <Question logic={logic} />
      ) : (
        <Choices logic={logic} session={session} describedBy={describedBy} />
      )}
    </div>
  );
}

function Item({ logic, session }: ItemProps): JSX.Element {
  const text = messages.value;
  const id = useId();
  const { title, cover, readFor, summary, reason, refused } = session;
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
      {refused ? <Decision logic={logic} session={session} describedBy={id} /> : null}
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
