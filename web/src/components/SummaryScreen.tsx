import type { JSX } from "preact";

import type { Logic } from "../logic";
import { fill, messages } from "../messages";
import { ReadFor, SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { TextArea } from "./ui/Field";
import { ScreenFrame } from "./ui/ScreenFrame";

/** That photos are better taken again, with the way to them. The region stays while it is empty. */
function RetakeWarning({ logic, toPhotos }: { readonly logic: Logic; readonly toPhotos: () => void }): JSX.Element {
  const notice = logic.scanning.retakeNotice.value;
  return (
    <div class={notice === null ? undefined : "notice"}>
      <p role="status">{notice === null ? "" : fill(messages.value[notice.message], notice.values)}</p>
      {notice === null ? null : <Button press={toPhotos}>{messages.value.showPhotosAction}</Button>}
    </div>
  );
}

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const room = logic.view.summaryRoom.value;
  const toPhotos = (): void => {
    logic.reading.markScanned(false);
  };
  return (
    <ScreenFrame
      title={text.summaryTitle}
      // Back to the camera: the pages can be photographed until the summary is handed in.
      back={toPhotos}
      later={logic.view.finishLater}
      primary={{
        label: text.submitSummaryAction,
        act: logic.reading.submit,
        sendsFields: true,
        unavailable: !logic.view.canHandIn.value,
      }}
      warning={<RetakeWarning logic={logic} toPhotos={toPhotos} />}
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
