import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ScreenFrame } from "./ScreenFrame";

export function SubmittedScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.submittedTitle}>
      <p class="book-title">{logic.view.bookTitle.value}</p>
      <p>{fill(text.readingTimeWas, { time: logic.view.elapsed.value })}</p>
      {logic.view.summarySaved.value ? <p>{text.summarySaved}</p> : null}
      <blockquote>{logic.view.summary.value}</blockquote>
      <button type="button" onClick={logic.view.showBooks}>
        {text.backToBooksAction}
      </button>
    </ScreenFrame>
  );
}
