import type { JSX } from "preact";

import type { CameraNote, Logic } from "../logic";
import { fill, messages } from "../messages";
import { readOnOf } from "./read-on";
import { ReadFor, SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { TextArea } from "./ui/Field";
import { ScreenFrame } from "./ui/ScreenFrame";

/** A sentence about the photos in a live region, which stays while it is empty. */
function Note({ note }: { readonly note: CameraNote | null }): JSX.Element {
  return <p role="status">{note === null ? "" : fill(messages.value[note.message], note.values)}</p>;
}

/** The way to say that the missing pages are fine, where it is offered. */
function AcceptMissing({ logic }: { readonly logic: Logic }): JSX.Element | null {
  const toAccept = logic.scanning.missingToAccept.value;
  return toAccept === null ? null : (
    <Button
      press={() => {
        logic.reading.acceptMissing(toAccept);
      }}
    >
      {messages.value.acceptPhotoAction}
    </Button>
  );
}

/** That photos are better taken again or pages seem to be missing, with the ways to answer. */
function PhotoWarning({ logic, toPhotos }: { readonly logic: Logic; readonly toPhotos: () => void }): JSX.Element {
  const retake = logic.scanning.retakeNotice.value;
  const missing = logic.scanning.missingNotice.value;
  const isShown = retake !== null || missing !== null;
  return (
    <div class={isShown ? "notice" : undefined}>
      <Note note={retake} />
      <Note note={missing} />
      {isShown ? <Button press={toPhotos}>{messages.value.showPhotosAction}</Button> : null}
      <AcceptMissing logic={logic} />
    </div>
  );
}

/** The question of the summary, its field, and that it can be left empty where none is asked. */
function SummaryField({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const room = logic.view.summaryRoom.value;
  return (
    <>
      <TextArea
        label={text.summaryLabel}
        hint={text[logic.view.summaryHint.value]}
        hintFirst
        room={room === null ? undefined : fill(text[room.message], room.values)}
        value={logic.view.draft.value}
        onChange={logic.reading.changeDraft}
      />
      {logic.view.summaryOptional.value ? <p>{text.summaryOptional}</p> : null}
    </>
  );
}

/** The way back to the unknown words, where the reading session asks them. */
function wordsOf(logic: Logic): (() => void) | null {
  const shown = logic.reading.session.value;
  return shown.kind === "awaitingSummary" && shown.asksWords === true
    ? () => {
        logic.reading.markWordsDone(false);
      }
    : null;
}

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const hasField = logic.view.summaryField.value;
  const toPhotos = (): void => {
    logic.reading.markScanned(false);
  };
  return (
    <ScreenFrame
      title={hasField ? text.summaryTitle : text.handInTitle}
      // One screen back: to the unknown words where they are asked, else to the camera, because the pages can be
      // photographed until the summary is handed in.
      back={wordsOf(logic) ?? toPhotos}
      later={logic.view.finishLater}
      readOn={readOnOf(logic)}
      primary={{
        label: text.submitSummaryAction,
        act: logic.reading.submit,
        sendsFields: true,
        unavailable: !logic.view.canHandIn.value,
      }}
      warning={<PhotoWarning logic={logic} toPhotos={toPhotos} />}
    >
      <div>
        <SessionBook logic={logic} />
        <ReadFor logic={logic} />
      </div>
      {hasField ? <SummaryField logic={logic} /> : null}
    </ScreenFrame>
  );
}
