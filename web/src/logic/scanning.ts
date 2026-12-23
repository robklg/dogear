// The photos of the pages of a reading session. They stay in memory: a reload
// loses those not yet answered, and the pictures of those already read.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import { rejectionMessage } from "./message-keys";
import type {
  Clock,
  PhotoScaler,
  ReadingSessionReads,
  RecordedReadingSession,
  RejectionCode,
  ScanApi,
  ScannedPage,
  Scheduler,
  UuidSource,
} from "./ports";
import { createRead } from "./read";

export interface PagePhoto {
  /** The identifier under which the core server records the photo. */
  readonly id: string;
  /** The place of the photo among those of the reading session, from 1. */
  readonly nth: string;
  readonly message: MessageKey;
  /** The words of the photo, for the placeholder of the message. Empty until it is read. */
  readonly words: string;
  /** The numbers that its pages print, such as "42–43". Empty until it is read, and where none prints one. */
  readonly numbers: string;
  /** What its thumbnail shows, for the placeholders of the message. Null while it is read. */
  readonly tag: MessageKey | null;
  /** What its thumbnail is called: a number, the pages where known, and the state. */
  readonly name: MessageKey;
  /** What the details say of its page numbers, or null until it is read. */
  readonly pagesLine: MessageKey | null;
  /** Whether it waits for its answer. */
  readonly busy: boolean;
  /** Whether sending the same photo again can succeed. */
  readonly retry: boolean;
  /** Whether the core server gave no pages for it. */
  readonly failed: boolean;
  readonly image: Blob;
}

export interface Scanning {
  /** The photos of the reading session on the device, in the order in which they were taken. */
  readonly photos: ReadonlySignal<readonly PagePhoto[]>;
  /** The words read so far, as the core server counts them. The device counts them while it has no count. */
  readonly words: ReadonlySignal<number>;
  /** The pages read so far, counted as the words are. */
  readonly pages: ReadonlySignal<number>;
  /** Whether a photo waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** How often the core server has gained or lost pages. It never goes down. */
  readonly changes: ReadonlySignal<number>;
  /** What the way on to the summary says: skip, while no photo was taken. */
  readonly leaveLabel: ReadonlySignal<MessageKey>;
  /** The photo that the reader looks at, or null. */
  readonly opened: ReadonlySignal<PagePhoto | null>;
  readonly open: (id: string) => void;
  readonly close: () => void;
  readonly add: (image: Blob) => void;
  readonly retry: (id: string) => void;
  /** Take the photo from the list, and have the core server remove its pages. */
  readonly remove: (id: string) => void;
  /** Send what was not sent: when the network returns. */
  readonly wake: () => void;
}

export interface ScanningPorts {
  readonly api: ScanApi & ReadingSessionReads;
  readonly scheduler: Scheduler;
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

/** What the core server knows a photo by, and under whose sign-in it may be told of it. */
interface Recorded {
  readonly id: string;
  readonly sessionId: string;
  /** The account of the reading session: it is sent under no other sign-in. */
  readonly accountId: string;
}

interface Taken extends Recorded {
  /** When it was taken: of the photos of one page, the core server keeps the last. */
  readonly takenAt: string;
  readonly image: Blob;
  readonly outcome: Outcome;
}

const SENDING: Outcome = { kind: "sending" };
const NOT_SENT: Outcome = { kind: "notSent" };
// The refusals that another attempt with the same photo can overcome.
const PASSING: readonly RejectionCode[] = ["page_reading_unavailable", "reading_session_not_stopped"];

function wordsOf(pages: readonly ScannedPage[]): number {
  return pages.reduce((sum, page) => sum + page.words, 0);
}

function numbersOf(pages: readonly ScannedPage[]): string {
  return pages.flatMap((page) => (page.number === undefined ? [] : [String(page.number)])).join("–");
}

function shown({ id, image, outcome }: Taken, index: number): PagePhoto {
  const unread = {
    id,
    image,
    nth: String(index + 1),
    words: "",
    numbers: "",
    tag: null,
    name: "photoName",
    pagesLine: null,
    busy: false,
  } as const;
  const failed = { ...unread, tag: "failedTag", failed: true } as const;
  switch (outcome.kind) {
    case "sending":
      return { ...unread, message: "pageSending", busy: true, retry: false, failed: false };
    case "read": {
      const numbers = numbersOf(outcome.pages);
      const numbered = numbers !== "";
      return {
        ...unread,
        message: "pageRead",
        words: String(wordsOf(outcome.pages)),
        numbers,
        tag: numbered ? "pageTag" : "wordsTag",
        name: numbered ? "photoNamePages" : "photoName",
        pagesLine: numbered ? "photoPages" : "noPageNumber",
        retry: false,
        failed: false,
      };
    }
    case "notSent":
      return { ...failed, message: "pageNotSent", retry: true };
    case "refused":
      return { ...failed, message: rejectionMessage[outcome.code], retry: PASSING.includes(outcome.code) };
  }
}

interface Count {
  readonly words: number;
  readonly pages: number;
}

/** What the core server counts, or null while it counts no page of the reading session. */
interface Counted {
  readonly counted: Count | null;
}

function countedBy({ wordsRead, pagesRead }: RecordedReadingSession): Counted {
  const counts = wordsRead === undefined || pagesRead === undefined;
  return { counted: counts ? null : { words: wordsRead, pages: pagesRead } };
}

/** The pages that the photos show, a numbered page once. */
function countedPages(taken: readonly Taken[]): readonly ScannedPage[] {
  const read = taken.flatMap(({ outcome }) => (outcome.kind === "read" ? outcome.pages : []));
  const numbered = new Map(read.flatMap((page) => (page.number === undefined ? [] : [[page.number, page] as const])));
  return [...numbered.values(), ...read.filter((page) => page.number === undefined)];
}

export function createScanning(ports: ScanningPorts): Scanning {
  const taken = signal<readonly Taken[]>([]);
  const changes = signal(0);
  const openedId = signal<string | null>(null);
  // The photos that the reader removed, until the core server has answered for each.
  const removals = signal<readonly Recorded[]>([]);
  const removing = new Set<string>();

  const sessionId = computed(() => (ports.session.value.kind === "none" ? null : ports.session.value.id));
  // The reading session whose pages the core server has gained or lost, so that it has a count.
  const countedSession = signal<string | null>(null);
  const counting = createRead<string, Counted>({
    scheduler: ports.scheduler,
    key: computed(() => (countedSession.value === sessionId.value ? sessionId.value : null)),
    maySend: computed(() => ports.sender.value !== null),
    request: async (id) => {
      const answer = await ports.api.getReadingSession(id);
      return answer.kind === "confirmed" ? { kind: "confirmed", data: countedBy(answer.data) } : answer;
    },
    onNotSignedIn: ports.onNotSignedIn,
  });
  // The count of the core server, unless it may still hold a removed page or cannot be asked.
  const serverCount = computed(() => {
    const isRemoving = removals.value.some((removal) => removal.sessionId === sessionId.value);
    return isRemoving || counting.state.value.kind === "unreachable" ? null : (counting.value.value?.counted ?? null);
  });

  function tell(session: string): void {
    changes.value += 1;
    if (session !== sessionId.peek()) {
      return;
    }
    if (countedSession.peek() === session) {
      void counting.refresh();
    } else {
      // The new key is asked for.
      countedSession.value = session;
    }
  }
  const ofSession = computed(() => taken.value.filter((photo) => photo.sessionId === sessionId.value));
  const photos = computed(() => ofSession.value.map(shown));

  function put(id: string, outcome: Outcome): void {
    taken.value = taken.peek().map((photo) => (photo.id === id ? { ...photo, outcome } : photo));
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

  function expired(signIn: number): void {
    if (signIn === signIns) {
      ports.onNotSignedIn();
    }
  }

  async function read(photo: Taken): Promise<Outcome> {
    await ports.flush();
    if (ports.sender.peek() !== photo.accountId || stopIsUnsent(photo.sessionId)) {
      return NOT_SENT;
    }
    const scaled = await ports.photos.scale(photo.image);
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
        expired(signIn);
        return NOT_SENT;
      case "unreachable":
        return NOT_SENT;
    }
  }

  async function sendRemoval(removal: Recorded): Promise<void> {
    removing.add(removal.id);
    const signIn = signIns;
    const answer = await ports.api.removeScan(removal.sessionId, removal.id);
    removing.delete(removal.id);
    if (answer.kind === "unreachable") {
      return;
    }
    if (answer.kind === "notSignedIn") {
      expired(signIn);
      return;
    }
    // Removed, or refused for a reading session that the core server does not have. A count that
    // was asked for before may still hold the page.
    if (removal.sessionId === sessionId.peek()) {
      counting.update(() => ({ counted: null }));
    }
    removals.value = removals.peek().filter((other) => other.id !== removal.id);
    tell(removal.sessionId);
  }

  function sendRemovals(): void {
    for (const removal of removals.peek()) {
      if (removal.accountId === ports.sender.peek() && !removing.has(removal.id)) {
        void sendRemoval(removal);
      }
    }
  }

  function forget(photo: Recorded, outcome: Outcome): void {
    // The core server stored nothing of a photo that it refused.
    if (outcome.kind === "refused") {
      return;
    }
    removals.value = [...removals.peek(), { id: photo.id, sessionId: photo.sessionId, accountId: photo.accountId }];
    sendRemovals();
  }

  async function send(photo: Taken): Promise<void> {
    const outcome = await read(photo);
    if (!taken.peek().some((other) => other.id === photo.id)) {
      // Removed while it was read: the core server is told after the answer, or after the lack of one.
      forget(photo, outcome);
      return;
    }
    put(photo.id, outcome);
    if (outcome.kind === "read") {
      tell(photo.sessionId);
    }
  }

  function resend(photo: Taken): void {
    put(photo.id, SENDING);
    void send({ ...photo, outcome: SENDING });
  }

  // Also a photo of an earlier reading session: the reader may have started the next one.
  function wake(): void {
    for (const photo of taken.peek()) {
      if (photo.accountId === ports.sender.peek() && photo.outcome.kind === "notSent") {
        resend(photo);
      }
    }
    sendRemovals();
    void counting.wake();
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
    photos,
    changes,
    words: computed(() => serverCount.value?.words ?? wordsOf(countedPages(ofSession.value))),
    pages: computed(() => serverCount.value?.pages ?? countedPages(ofSession.value).length),
    sending: computed(() => ofSession.value.some((photo) => photo.outcome.kind === "sending")),
    leaveLabel: computed(() => (ofSession.value.length === 0 ? "skipScanAction" : "scanDoneAction")),
    opened: computed(() => photos.value.find((photo) => photo.id === openedId.value) ?? null),
    open: (id) => {
      openedId.value = id;
    },
    close: () => {
      openedId.value = null;
    },
    add: (image) => {
      const id = sessionId.peek();
      const accountId = ports.account.peek();
      if (id === null || accountId === null) {
        return;
      }
      const takenAt = new Date(ports.clock.now()).toISOString();
      const photo: Taken = { id: ports.newId(), sessionId: id, accountId, takenAt, image, outcome: SENDING };
      // A photo of an earlier reading session shows nowhere: it is kept only while it is still sent.
      const kept = taken
        .peek()
        .filter((other) => other.sessionId === id || other.outcome.kind === "sending" || other.outcome.kind === "notSent");
      taken.value = [...kept, photo];
      void send(photo);
    },
    retry: (id) => {
      const photo = taken.peek().find((other) => other.id === id);
      if (photo !== undefined && photo.outcome.kind !== "sending") {
        resend(photo);
      }
    },
    remove: (id) => {
      const photo = taken.peek().find((other) => other.id === id);
      if (photo === undefined) {
        return;
      }
      openedId.value = null;
      taken.value = taken.peek().filter((other) => other.id !== id);
      if (photo.outcome.kind !== "sending") {
        forget(photo, photo.outcome);
      }
    },
  };
}
