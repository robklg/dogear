import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { TextArea } from "./ui/Field";
import { ScreenFrame } from "./ui/ScreenFrame";

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame
      title={text.summaryTitle}
      primary={{ label: text.submitSummaryAction, act: logic.reading.submit, sendsFields: true }}
    >
      <div>
        <p>{logic.view.bookTitle.value}</p>
        <p class="hint">{fill(text.readingTimeWas, { time: logic.view.elapsed.value })}</p>
      </div>
      <TextArea label={text.summaryLabel} value={logic.view.draft.value} onChange={logic.reading.changeDraft} />
    </ScreenFrame>
  );
}
