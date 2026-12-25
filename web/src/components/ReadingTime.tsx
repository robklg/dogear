import type { JSX } from "preact";
import { useRef } from "preact/hooks";

import type { Logic, TimePanel, TimeShown } from "../logic";
import { fill, messages } from "../messages";
import { PanelDialog } from "./PanelDialog";
import { Button } from "./ui/Button";
import { TextField } from "./ui/Field";
import { Alert } from "./ui/Notice";
import { focusScreenHeading } from "./ui/ScreenFrame";

/** The field for the minutes that the reader read. */
function Panel({ logic, panel }: { readonly logic: Logic; readonly panel: TimePanel }): JSX.Element {
  const text = messages.value;
  const field = useRef<HTMLInputElement | null>(null);
  const { type, save, close } = logic.timeEditor;
  const values = { timer: panel.timer };
  return (
    <PanelDialog name={text.timeViewLabel} close={close} first={field}>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <TextField
          label={text.timeField}
          hint={fill(text.timeFieldHint, values)}
          inputmode="numeric"
          autocomplete="off"
          value={panel.value}
          onChange={type}
          field={field}
        />
        <Alert message={panel.refused ? "timeRefused" : null} values={values} />
        <div class="page-actions">
          <Button sendsForm>{text.timeSaveAction}</Button>
          <Button press={close}>{text.timeCancelAction}</Button>
        </div>
      </form>
    </PanelDialog>
  );
}

/** The question about a timer that ran far longer, with its three answers. */
function Question({ logic, time }: { readonly logic: Logic; readonly time: TimeShown }): JSX.Element | null {
  const text = messages.value;
  const { question, readingSessionId, timer } = time;
  if (question === null) {
    return null;
  }
  // The buttons leave with the answer, so the focus moves on to the heading.
  const take = (minutes: number): void => {
    logic.timeEditor.take(readingSessionId, minutes);
    focusScreenHeading();
  };
  return (
    <div class="row">
      <Button
        press={() => {
          take(question.minutes);
        }}
      >
        {fill(text[question.yes.message], question.yes.values)}
      </Button>
      <Button
        press={() => {
          logic.timeEditor.open(time);
        }}
      >
        {text.timeChangeAction}
      </Button>
      <Button
        press={() => {
          take(timer);
        }}
      >
        {text.timerRightAction}
      </Button>
    </div>
  );
}

/** The button that opens the field, where nothing is asked. */
function Change({ logic, time }: { readonly logic: Logic; readonly time: TimeShown }): JSX.Element | null {
  return time.question === null ? (
    <Button
      variant="text"
      name={messages.value.changeTimeLabel}
      press={() => {
        logic.timeEditor.open(time);
      }}
    >
      {messages.value.changeTimeAction}
    </Button>
  ) : null;
}

/** The question in words. It stays in the page while it is empty, so that it is announced when it comes. */
function Asked({ time }: { readonly time: TimeShown }): JSX.Element {
  const text = messages.value;
  const line = time.question?.line;
  return (
    <section aria-label={text.timeViewLabel} aria-live="polite">
      {line === undefined ? null : <p>{fill(text[line.message], line.values)}</p>}
    </section>
  );
}

/** The way to change the reading time of a handed-in reading session. */
export function ReadingTime({ logic, time }: { readonly logic: Logic; readonly time: TimeShown | null }): JSX.Element | null {
  const panel = logic.timeEditor.panel.value;
  if (time === null) {
    return null;
  }
  return (
    <div>
      <Asked time={time} />
      <Question logic={logic} time={time} />
      <Change logic={logic} time={time} />
      {panel?.readingSessionId === time.readingSessionId ? <Panel logic={logic} panel={panel} /> : null}
    </div>
  );
}
