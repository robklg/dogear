// The photos of the pages of a reading session. They stay in memory until the
// core server has read them: a reload loses those not yet answered.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import { rejectionMessage } from "./message-keys";
import type { Clock, PhotoScaler, RejectionCode, ScanApi, ScannedPage, UuidSource } from "./ports";

export interface PagePhoto {
  /** The identifier under which the core server records the photo. */
  readonly id: string;
  readonly message: MessageKey;
  /** The words of the photo, for the placeholder of the message. Empty until it is read. */
  readonly words: string;
  /** Whether sending the same photo again can succeed. */
  readonly retry: boolean;
  /** Whether the core server gave no pages for it. */
  readonly failed: boolean;
}

export interface Scanning {
  /** The photos of the reading session on the device, in the order in which they were taken. */
  readonly photos: ReadonlySignal<readonly PagePhoto[]>;
  /** The words read so far. A numbered page counts once. */
  readonly words: ReadonlySignal<number>;
  /** Whether a photo waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** How many photos of the device were read. It never goes down. */
  readonly answered: ReadonlySignal<number>;
  /** What the way on to the summary says: skip, while no photo was taken. */
  readonly leaveLabel: ReadonlySignal<MessageKey>;
  readonly add: (image: Blob) => void;
  readonly retry: (id: string) => void;
  readonly remove: (id: string) => void;
  /** Send the photos that were not sent: when the network returns. */
  readonly wake: () => void;
}

export interface ScanningPorts {
  readonly api: ScanApi;
  readonly photos: PhotoScaler;
  readonly session: ReadonlySignal<DeviceReadingSession>;
  readonly pendingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /** Send the pending writes now. */
  readonly flush: () => Promise<void>;
  readonly newId: UuidSource;
  readonly clock: Clock;
  /** The account whose state the device shows, or null. A photo belongs to it. */
  readonly account: ReadonlySignal<string | null>;
  /** The account whose sign-in the core server confirmed, or null. */
  readonly sender: ReadonlySignal<string | null>;
  readonly onNotSignedIn: () => void;
}

type Outcome =
  | { readonly kind: "sending" }
  | { readonly kind: "read"; readonly pages: readonly ScannedPage[] }
  | { readonly kind: "notSent" }
  | { readonly kind: "refused"; readonly code: RejectionCode };

interface Taken {
  readonly id: string;
  readonly sessionId: string;
  /** The account of the reading session: it is sent under no other sign-in. */
  readonly accountId: string;
  /** When it was taken: the core server keeps the pages in this order. */
  readonly takenAt: string;
  /** Kept until the core server has read it. */
  readonly image: Blob | null;
  readonly outcome: Outcome;
}

const SENDING: Outcome = { kind: "sending" };
const NOT_SENT: Outcome = { kind: "notSent" };
// The refusals that another attempt with the same photo can overcome.
const PASSING: readonly RejectionCode[] = ["page_reading_unavailable", "reading_session_not_stopped"];

function wordsOf(pages: readonly ScannedPage[]): number {
  return pages.reduce((sum, page) => sum + page.words, 0);
}

function shown({ id, outcome }: Taken): PagePhoto {
  const unread = { id, words: "" };
  switch (outcome.kind) {
    case "sending":
      return { ...unread, message: "pageSending", retry: false, failed: false };
    case "read":
      return { id, message: "pageRead", words: String(wordsOf(outcome.pages)), retry: false, failed: false };
    case "notSent":
      return { ...unread, message: "pageNotSent", retry: true, failed: true };
    case "refused":
      return { ...unread, message: rejectionMessage[outcome.code], retry: PASSING.includes(outcome.code), failed: true };
  }
}

function total(taken: readonly Taken[]): number {
  const read = taken.flatMap(({ outcome }) => (outcome.kind === "read" ? outcome.pages : []));
  const numbered = new Map(read.flatMap((page) => (page.number === undefined ? [] : [[page.number, page] as const])));
  return wordsOf([...numbered.values(), ...read.filter((page) => page.number === undefined)]);
}

export function createScanning(ports: ScanningPorts): Scanning {
  const taken = signal<readonly Taken[]>([]);

  const sessionId = computed(() => (ports.session.value.kind === "none" ? null : ports.session.value.id));
  const ofSession = computed(() => taken.value.filter((photo) => photo.sessionId === sessionId.value));

  function put(id: string, change: Partial<Taken>): void {
    taken.value = taken.peek().map((photo) => (photo.id === id ? { ...photo, ...change } : photo));
  }

  // The core server takes photos of a reading session once it knows that it is stopped.
  function stopIsUnsent(id: string): boolean {
    return ports.pendingWrites
      .peek()
      .some((write) => (write.kind === "start" || write.kind === "stop") && write.readingSessionId === id);
  }

  // Counts the changes of the sign-in: an answer of an ended one says nothing about the one of now.
  let signIns = 0;
  ports.sender.subscribe(() => {
    signIns += 1;
  });

  async function read(photo: Taken, image: Blob): Promise<Outcome> {
    await ports.flush();
    if (ports.sender.peek() !== photo.accountId || stopIsUnsent(photo.sessionId)) {
      return NOT_SENT;
    }
    const scaled = await ports.photos.scale(image);
    if (scaled === null) {
      return { kind: "refused", code: "page_photo_malformed" };
    }
    const signIn = signIns;
    const answer = await ports.api.scanPages(photo.sessionId, photo.id, scaled, photo.takenAt);
    switch (answer.kind) {
      case "confirmed":
        return { kind: "read", pages: answer.data.pages };
      case "rejected":
        return { kind: "refused", code: answer.code };
      case "notSignedIn":
        if (signIn === signIns) {
          ports.onNotSignedIn();
        }
        return NOT_SENT;
      case "unreachable":
        return NOT_SENT;
    }
  }

  async function send(photo: Taken): Promise<void> {
    if (photo.image !== null) {
      const outcome = await read(photo, photo.image);
      put(photo.id, outcome.kind === "read" ? { outcome, image: null } : { outcome });
    }
  }

  function resend(photo: Taken): void {
    put(photo.id, { outcome: SENDING });
    void send({ ...photo, outcome: SENDING });
  }

  // Also a photo of an earlier reading session: the reader may have started the next one.
  function wake(): void {
    for (const photo of taken.peek()) {
      if (photo.accountId === ports.sender.peek() && photo.outcome.kind === "notSent") {
        resend(photo);
      }
    }
  }

  // A photo waits for the sign-in and for the writes of the device, such as the stop.
  const ready = computed(() => ports.sender.value !== null && ports.pendingWrites.value.length === 0);
  ready.subscribe((isReady) => {
    if (isReady) {
      wake();
    }
  });

  return {
    wake,
    photos: computed(() => ofSession.value.map(shown)),
    words: computed(() => total(ofSession.value)),
    sending: computed(() => ofSession.value.some((photo) => photo.outcome.kind === "sending")),
    leaveLabel: computed(() => (ofSession.value.length === 0 ? "skipScanAction" : "scanDoneAction")),
    answered: computed(() => taken.value.filter((photo) => photo.outcome.kind === "read").length),
    add: (image) => {
      const id = sessionId.peek();
      const accountId = ports.account.peek();
      if (id === null || accountId === null) {
        return;
      }
      const takenAt = new Date(ports.clock.now()).toISOString();
      const photo: Taken = { id: ports.newId(), sessionId: id, accountId, takenAt, image, outcome: SENDING };
      taken.value = [...taken.peek(), photo];
      void send(photo);
    },
    retry: (id) => {
      const photo = taken.peek().find((other) => other.id === id);
      if (photo !== undefined && photo.outcome.kind !== "sending") {
        resend(photo);
      }
    },
    remove: (id) => {
      taken.value = taken.peek().filter((photo) => photo.id !== id);
    },
  };
}
