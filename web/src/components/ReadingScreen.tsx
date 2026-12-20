import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { ScreenFrame } from "./ScreenFrame";

export function ReadingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.readingTitle}>
      <p class="book-title">{logic.view.bookTitle.value}</p>
      <p id="reading-time-label">{text.readingTime}</p>
      <p class="reading-time" role="timer" aria-labelledby="reading-time-label">
        {logic.view.elapsed.value}
      </p>
      <button type="button" onClick={logic.reading.stop}>
        {text.stopReadingAction}
      </button>
    </ScreenFrame>
  );
}
