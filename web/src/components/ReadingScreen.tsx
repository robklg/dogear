import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ReadingCamera } from "./ReadingCamera";
import { SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { Figure } from "./ui/Figure";
import { Icon } from "./ui/Icon";
import { ScreenFrame } from "./ui/ScreenFrame";

interface TimerProps {
  readonly logic: Logic;
  /** What the reader should know of the time. */
  readonly hint: string;
  readonly children: JSX.Element | null;
}

/** The way to the camera for pages, with the number of photos that the device holds (SCAN-057). */
function CameraButton({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const text = messages.value;
  const count = logic.readingCamera.taken.value.length;
  if (!logic.readingCamera.offered.value) {
    return null;
  }
  return (
    <Button
      variant="icon"
      name={count === 0 ? text.photographPagesLabel : fill(text.photographPagesCounted, { count: String(count) })}
      press={logic.readingCamera.open}
    >
      <Icon name="camera" />
      {count === 0 ? null : <span>{count}</span>}
    </Button>
  );
}

/** The book, the reading time and the other things to do with it. */
function Timer({ logic, hint, children }: TimerProps): JSX.Element {
  return (
    <>
      <SessionBook logic={logic} />
      <div class="timer">
        <p id="reading-time-label" class="visually-hidden">
          {messages.value.readingTime}
        </p>
        <Figure value={logic.view.elapsed.value} role="timer" labelledBy="reading-time-label" />
        <p class="hint">{hint}</p>
        <div class="timer-actions">
          {children}
          <CameraButton logic={logic} />
        </div>
      </div>
    </>
  );
}

/**
 * The screen while the timer runs, while it is paused, and while the camera for pages is open. Each is a frame of
 * its own: the focus moves to its heading, and no second press of a key falls on the action of the other.
 */
export function ReadingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const { canPause, canReadOn, pause, readOn, stop } = logic.reading;
  if (logic.readingCamera.isOpen.value) {
    return <ReadingCamera key="camera" logic={logic} />;
  }
  return canReadOn.value ? (
    <ScreenFrame
      key="paused"
      title={text.pausedTitle}
      theme="dark"
      later={logic.view.finishLater}
      primary={{ label: text.readOnAction, act: readOn }}
    >
      <Timer logic={logic} hint={text.pausedHint}>
        <Button press={stop}>{text.stopReadingAction}</Button>
      </Timer>
    </ScreenFrame>
  ) : (
    <ScreenFrame key="running" title={text.readingTitle} theme="dark" primary={{ label: text.stopReadingAction, act: stop }}>
      <Timer logic={logic} hint={text.readingPutDown}>
        {canPause.value ? <Button press={pause}>{text.pauseAction}</Button> : null}
      </Timer>
    </ScreenFrame>
  );
}
