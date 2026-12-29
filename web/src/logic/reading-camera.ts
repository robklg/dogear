// The camera for pages while a reader reads: it pauses the timer, holds what
// was taken and asks at most once for a photo to take again.
import { computed, effect, signal, untracked, type ReadonlySignal } from "@preact/signals";

import type { MessageKey, Sentence } from "../messages";
import type { Reading } from "./reading";
import type { PagePhoto, Scanning } from "./scanning";

export interface ReadingCamera {
  /** Whether the reading screen offers the camera. */
  readonly offered: ReadonlySignal<boolean>;
  readonly isOpen: ReadonlySignal<boolean>;
  /** The photos of the reading session on the device, with nothing of what became of them but whether each waits. */
  readonly taken: ReadonlySignal<
    readonly { readonly id: string; readonly image: Blob | null; readonly isAwaited: boolean }[]
  >;
  /** The retake request, or null. */
  readonly request: ReadonlySignal<{
    readonly image: Blob | null;
    readonly sentence: Sentence;
    readonly isChosen: boolean;
  } | null>;
  readonly closeLabel: ReadonlySignal<MessageKey>;
  readonly open: () => void;
  readonly close: () => void;
  /** Take the next photo in place of the one that is asked for, and the way back. */
  readonly takeAgain: () => void;
  readonly cancelRetake: () => void;
  readonly shutter: () => (image: Blob | null) => void;
}

export interface ReadingCameraPorts {
  readonly reading: Pick<Reading, "session" | "canPause" | "pause" | "readOn">;
  readonly scanning: Scanning;
}

interface Opening {
  readonly sessionId: string;
  /** Whether the camera paused the timer, so that the close lets it run again. */
  readonly ran: boolean;
  /** The thumbnails that were there. These and the stored ones are the photos that can be asked for. */
  readonly earlier: ReadonlySet<string>;
}

/** What the request says of its photo: its pages by their told numbers, else what the scan screen says of it. */
function sentenceOf({ toRetake, mark, message }: PagePhoto): Sentence {
  if (toRetake !== null) {
    const id = toRetake.length === 1 ? "retakeOnePage" : "retakeSomePages";
    return { message: id, values: { numbers: toRetake.join(", ") } };
  }
  return mark === null ? { message, values: {} } : { message: "retakeThis", values: {} };
}

export function createReadingCamera({ reading, scanning }: ReadingCameraPorts): ReadingCamera {
  const opening = signal<Opening | null>(null);
  // The thumbnail of the photo that is asked for.
  const asked = signal<string | null>(null);
  // The one whose retake is taken and not encoded yet.
  const taking = signal<string | null>(null);

  const isOpen = computed(() => {
    const shown = reading.session.value;
    return shown.kind === "paused" && shown.id === opening.value?.sessionId;
  });

  function forget(): void {
    opening.value = null;
    asked.value = null;
    taking.value = null;
    scanning.stopRetaking();
  }

  // Another tab may read on, stop or discard. A later pause by hand then opens no camera.
  effect(() => {
    if (opening.value !== null && !isOpen.value) {
      untracked(forget);
    }
  });

  // One request at a time, while the camera is open.
  effect(() => {
    const current = opening.value;
    const photos = scanning.photos.value;
    const thumbnail = asked.value;
    const isTaking = taking.value !== null;
    // The camera can open before the stored photos are read.
    const stored = scanning.fromStore.value;
    if (current === null || !isOpen.value) {
      return;
    }
    untracked(() => {
      if (thumbnail !== null) {
        const photo = photos.find((other) => other.thumbnailId === thumbnail);
        if (!isTaking && photo?.needsRetake !== true) {
          if (scanning.retaking.peek()?.thumbnailId === thumbnail) {
            scanning.stopRetaking();
          }
          asked.value = null;
        }
        return;
      }
      const isEarlier = (id: string): boolean => current.earlier.has(id) || stored.has(id);
      const next = photos.find((photo) => photo.mayAsk && isEarlier(photo.thumbnailId));
      if (next !== undefined) {
        asked.value = next.thumbnailId;
        scanning.markAsked(next.thumbnailId);
      }
    });
  });

  const askedPhoto = computed(() => scanning.photos.value.find((photo) => photo.thumbnailId === asked.value) ?? null);
  const isChosen = computed(
    () => asked.value !== null && (taking.value ?? scanning.retaking.value?.thumbnailId) === asked.value,
  );

  return {
    offered: computed(() => reading.session.value.kind === "paused" || reading.canPause.value),
    isOpen,
    taken: computed(() =>
      scanning.photos.value.map(({ thumbnailId, image, isAwaited }) => ({ id: thumbnailId, image, isAwaited })),
    ),
    request: computed(() => {
      const photo = isOpen.value ? askedPhoto.value : null;
      return photo === null ? null : { image: photo.image, sentence: sentenceOf(photo), isChosen: isChosen.value };
    }),
    closeLabel: computed(() => (opening.value?.ran === true ? "readOnAction" : "closePhoto")),
    open: () => {
      const ran = reading.canPause.peek();
      if (!ran && reading.session.peek().kind !== "paused") {
        return;
      }
      const earlier = new Set(scanning.photos.peek().map((photo) => photo.thumbnailId));
      if (ran) {
        reading.pause();
      }
      const shown = reading.session.peek();
      // Another tab may have stopped meanwhile: then nothing was paused.
      if (shown.kind === "paused") {
        opening.value = { sessionId: shown.id, ran, earlier };
        scanning.recount();
      }
    },
    close: () => {
      const current = opening.peek();
      if (current === null) {
        return;
      }
      forget();
      if (current.ran) {
        reading.readOn();
      }
    },
    takeAgain: () => {
      const photo = askedPhoto.peek();
      if (photo !== null) {
        scanning.retake(photo.id);
      }
    },
    cancelRetake: scanning.stopRetaking,
    shutter: () => {
      const thumbnail = asked.peek();
      const isRetake = thumbnail !== null && scanning.retaking.peek()?.thumbnailId === thumbnail;
      const use = scanning.shutter();
      if (!isRetake) {
        return use;
      }
      // The request stands until the camera has given the picture.
      taking.value = thumbnail;
      return (image) => {
        use(image);
        if (taking.peek() === thumbnail) {
          taking.value = null;
          // Another request may stand already, once the photo of this one needs nothing more.
          if (image !== null && asked.peek() === thumbnail) {
            asked.value = null;
          }
        }
      };
    },
  };
}
