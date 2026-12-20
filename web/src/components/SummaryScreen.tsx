import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { SCREEN_TITLE_ID, ScreenFrame } from "./ScreenFrame";

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  return (
    <ScreenFrame title={text.summaryTitle}>
      <p class="book-title">{logic.view.bookTitle.value}</p>
      <p>{fill(text.readingTimeWas, { time: logic.view.elapsed.value })}</p>
      <form
        aria-labelledby={SCREEN_TITLE_ID}
        onSubmit={(event) => {
          event.preventDefault();
          logic.reading.submit();
        }}
      >
        <label for="summary-text">{text.summaryLabel}</label>
        <textarea
          id="summary-text"
          rows={8}
          value={logic.view.draft.value}
          onInput={(event) => {
            logic.reading.changeDraft(event.currentTarget.value);
          }}
        />
        <button type="submit">{text.submitSummaryAction}</button>
      </form>
    </ScreenFrame>
  );
}
