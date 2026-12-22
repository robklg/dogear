import type { JSX } from "preact";

import type { Logic } from "../logic";
import { messages } from "../messages";
import { ReadFor, SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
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
        <SessionBook logic={logic} />
        <ReadFor logic={logic} />
      </div>
      <TextArea
        label={text.summaryLabel}
        hint={text[logic.view.summaryHint.value]}
        hintFirst
        value={logic.view.draft.value}
        onChange={logic.reading.changeDraft}
      />
      <Button
        variant="text"
        press={() => {
          logic.reading.markScanned(false);
        }}
      >
        {text.scanPagesAction}
      </Button>
    </ScreenFrame>
  );
}
