import type { JSX } from "preact";
import { useId } from "preact/hooks";

import type { CameraNote, Logic } from "../logic";
import { fill, messages, sayOf } from "../messages";
import { readOnOf } from "./read-on";
import { ReadFor, SessionBook } from "./SessionBook";
import { Button } from "./ui/Button";
import { TextArea } from "./ui/Field";
import { ScreenFrame, type PrimaryAction } from "./ui/ScreenFrame";

/** A sentence about the photos in a live region, which stays while it is empty. */
function Note({ note }: { readonly note: CameraNote | null }): JSX.Element {
  return <p role="status">{note === null ? "" : sayOf(note)}</p>;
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

/** The way to go on without the summary, with what that costs. */
export function Skip({ skip }: { readonly skip: () => void }): JSX.Element {
  const text = messages.value;
  const costId = useId();
  return (
    <div>
      <p class="hint" id={costId}>
        {text.skipSummaryCost}
      </p>
      <Button press={skip} describedBy={costId}>
        {text.skipSummaryAction}
      </Button>
    </div>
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

/** The primary action of both summary screens. */
function handInOf(logic: Logic): PrimaryAction {
  return {
    label: messages.value.submitSummaryAction,
    act: logic.reading.submit,
    sendsFields: true,
    unavailable: !logic.view.canHandIn.value,
  };
}

/** The book and the reading time, the field where there is one, and the skip where it is offered. */
function Parts({ logic }: { readonly logic: Logic }): JSX.Element {
  const moment = logic.view.summaryMoment.value;
  return (
    <>
      <div>
        <SessionBook logic={logic} />
        {moment === null ? null : <p class="hint moment">{moment}</p>}
        <ReadFor logic={logic} />
      </div>
      {logic.view.summaryField.value ? <SummaryField logic={logic} /> : null}
      {logic.view.summarySkippable.value ? <Skip skip={logic.view.skipSummary} /> : null}
    </>
  );
}

/** Before the hand-in, with the ways back to the words and the photos, on to the books and back to the book. */
function BeforeHandIn({ logic }: { readonly logic: Logic }): JSX.Element {
  const text = messages.value;
  const toPhotos = (): void => {
    logic.reading.markScanned(false);
  };
  return (
    <ScreenFrame
      title={logic.view.summaryField.value ? text.summaryTitle : text.handInTitle}
      // One screen back: to the unknown words where they are asked, else to the camera, because the pages can be
      // photographed until the summary is handed in.
      back={wordsOf(logic) ?? toPhotos}
      later={logic.view.finishLater}
      readOn={readOnOf(logic)}
      primary={handInOf(logic)}
      warning={<PhotoWarning logic={logic} toPhotos={toPhotos} />}
    >
      <Parts logic={logic} />
    </ScreenFrame>
  );
}

export function SummaryScreen({ logic }: { readonly logic: Logic }): JSX.Element {
  // A reading session that is handed in already takes only the summary that was skipped.
  return logic.view.writingSummary.value ? (
    <ScreenFrame title={messages.value.summaryTitle} back={logic.view.leaveSummary} primary={handInOf(logic)}>
      <Parts logic={logic} />
    </ScreenFrame>
  ) : (
    <BeforeHandIn logic={logic} />
  );
}
