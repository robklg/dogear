import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ReadFor, SessionBook } from "./SessionBook";
import { TextArea } from "./ui/Field";
import { ScreenFrame } from "./ui/ScreenFrame";

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const room = logic.view.summaryRoom.value;
  return (
    <ScreenFrame
      title={text.summaryTitle}
      // Back to the camera: the pages can be photographed until the summary is handed in.
      back={() => {
        logic.reading.markScanned(false);
      }}
      later={logic.view.finishLater}
      primary={{
        label: text.submitSummaryAction,
        act: logic.reading.submit,
        sendsFields: true,
        unavailable: !logic.view.canHandIn.value,
      }}
    >
      <div>
        <SessionBook logic={logic} />
        <ReadFor logic={logic} />
      </div>
      <TextArea
        label={text.summaryLabel}
        hint={text[logic.view.summaryHint.value]}
        hintFirst
        room={room === null ? undefined : fill(text[room.message], room.values)}
        value={logic.view.draft.value}
        onChange={logic.reading.changeDraft}
      />
    </ScreenFrame>
  );
}
