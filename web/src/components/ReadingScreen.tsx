import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { Cover } from "./ui/Cover";
import { Figure } from "./ui/Figure";
import { ScreenFrame } from "./ui/ScreenFrame";

export function ReadingScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const coverUrl = logic.view.bookCover.value;
  return (
    <ScreenFrame title={text.readingTitle} primary={{ label: text.stopReadingAction, act: logic.reading.stop }}>
      <div class="book">
        {coverUrl === null ? null : <Cover url={coverUrl} />}
        <p class="about">{logic.view.bookTitle.value}</p>
      </div>
      <div>
        <p id="reading-time-label" class="hint">
          {text.readingTime}
        </p>
        <Figure value={logic.view.elapsed.value} role="timer" labelledBy="reading-time-label" />
      </div>
    </ScreenFrame>
  );
}
