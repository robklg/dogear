import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ScreenFrame } from "./ui/ScreenFrame";

export function SubmittedScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.submittedTitle} primary={{ label: text.backToBooksAction, act: logic.view.showBooks }}>
      <div>
        <p>{logic.view.bookTitle.value}</p>
        <p class="hint">{fill(text.readingTimeWas, { time: logic.view.elapsed.value })}</p>
      </div>
      {logic.view.summarySaved.value ? <p>{text.summarySaved}</p> : null}
      <blockquote>{logic.view.summary.value}</blockquote>
    </ScreenFrame>
  );
}
