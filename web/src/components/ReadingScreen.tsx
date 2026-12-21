import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { SessionBook } from "./SessionBook";
import { Figure } from "./ui/Figure";
import { ScreenFrame } from "./ui/ScreenFrame";

export function ReadingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame
      title={text.readingTitle}
      theme="dark"
      primary={{ label: text.stopReadingAction, act: logic.reading.stop }}
    >
      <SessionBook logic={logic} />
      <div class="timer">
        <p id="reading-time-label" class="visually-hidden">
          {text.readingTime}
        </p>
        <Figure value={logic.view.elapsed.value} role="timer" labelledBy="reading-time-label" />
        <p class="hint">{text.readingPutDown}</p>
      </div>
    </ScreenFrame>
  );
}
