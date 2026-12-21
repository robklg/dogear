import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Cover } from "./Cover";
import { ScreenFrame } from "./ScreenFrame";

export function ReadingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const coverUrl = logic.view.bookCover.value;
  return (
    <ScreenFrame title={text.readingTitle}>
      <div class="book">
        {coverUrl === null ? null : <Cover url={coverUrl} />}
        <p class="book-title">{logic.view.bookTitle.value}</p>
      </div>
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
