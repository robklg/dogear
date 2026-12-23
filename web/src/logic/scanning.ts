// The photos of the pages of a reading session. The device keeps each photo,
// what became of it and each removal in its store, so that a reload loses none.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import type { DeviceReadingSession, PendingWrite } from "./device-record";
import { rejectionMessage } from "./message-keys";
import type {
  Clock,
  Photo,
  PhotoScaler,
  PhotoStore,
  ReadingSessionReads,
  RecordedPhoto,
  RecordedReadingSession,
  RejectionCode,
  ScanApi,
  ScannedPage,
  Scheduler,
  StoredOutcome,
  UuidSource,
} from "./ports";
import { createRead } from "./read";
import { parseStoredPhotos } from "./stored-photos";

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
  /** Whether there is something to count: a photo on the device, or a page that the core server counts. */
  readonly counted: ReadonlySignal<boolean>;
  /** Whether a photo waits for its answer. */
  readonly sending: ReadonlySignal<boolean>;
  /** Whether a photo or a removal waits that another attempt can deliver. */
  readonly waiting: ReadonlySignal<boolean>;
  /** Whether a photo waits that another attempt can deliver, so its pages are not read yet. */
  readonly unread: ReadonlySignal<boolean>;
  /** How often the core server has gained or lost pages. It never goes down. */
  readonly changes: ReadonlySignal<number>;
  /** What the way on to the summary says: skip, while there is nothing to count. */
  readonly leaveLabel: ReadonlySignal<MessageKey>;
  /** The photo that the reader looks at, or null. */
  readonly opened: ReadonlySignal<PagePhoto | null>;
  readonly open: (id: string) => void;
  readonly close: () => void;
  readonly add: (image: Blob) => void;
  readonly retry: (id: string) => void;
  /** Take the photo from the list, and have the core server remove its pages. */
  readonly remove: (id: string) => void;
  /** Ask the core server for its count: the device may hold none of the photos that it counts. */
  readonly recount: () => void;
  /** Send what waits: when the network returns, or when the reader asks. */
  readonly wake: () => void;
}

export interface ScanningPorts {
  readonly api: ScanApi & ReadingSessionReads;
  readonly scheduler: Scheduler;
  readonly photos: PhotoScaler;
  readonly store: PhotoStore;
  readonly session: ReadonlySignal<DeviceReadingSession>;
  readonly pendingWrites: ReadonlySignal<readonly PendingWrite[]>;
  /** Send the pending writes now. */
  readonly flush: () => Promise<void>;
  readonly newId: UuidSource;
  readonly clock: Clock;
  /**
   * The account of the reading session that the device shows, or null. A photo
   * belongs to it. It changes together with `session`.
   */
  readonly account: ReadonlySignal<string | null>;
  /** The account whose sign-in the core server confirmed, or null. */
  readonly sender: ReadonlySignal<string | null>;
  readonly onNotSignedIn: () => void;
}

type Outcome = StoredOutcome | { readonly kind: "sending" };

interface Taken extends RecordedPhoto {
  /** When it was taken: of the photos of one page, the core server keeps the last. */
  readonly takenAt: string;
  readonly image: Blob;
  /** The photo as it is sent and stored. Null until it is scaled, and when it cannot be. */
  readonly scaled: Photo | null;
  readonly outcome: Outcome;
}

const SENDING: Outcome = { kind: "sending" };
const NOT_SENT: StoredOutcome = { kind: "notSent" };
// The refusals that another attempt with the same photo can overcome.
const PASSING: readonly RejectionCode[] = ["page_reading_unavailable", "reading_session_not_stopped"];

/** Whether another attempt with the same photo can succeed. */
function canDeliver(outcome: Outcome): boolean {
  return outcome.kind === "notSent" || (outcome.kind === "refused" && PASSING.includes(outcome.code));
}

/** Whether the core server has said what became of the photo, for good. */
function isAnswered(outcome: Outcome): boolean {
  return outcome.kind !== "sending" && !canDeliver(outcome);
}

function imageOf({ bytes, mediaType }: Photo): Blob {
  // A copy, because a Blob takes no view of a shared buffer.
  return new Blob([new Uint8Array(bytes)], { type: mediaType });
}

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
      return { ...failed, message: rejectionMessage[outcome.code], retry: canDeliver(outcome) };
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
  const removals = signal<readonly RecordedPhoto[]>([]);
  // The photos and removals of which a request is under way.
  const underWay = signal<ReadonlySet<string>>(new Set());

  function begin(id: string): void {
    underWay.value = new Set([...underWay.peek(), id]);
  }

  function end(id: string): void {
    underWay.value = new Set([...underWay.peek()].filter((other) => other !== id));
  }

  const sessionId = computed(() => (ports.session.value.kind === "none" ? null : ports.session.value.id));
  // The reading session whose count is asked for.
  const countedSession = signal<string | null>(null);
  // The core server takes photos of a reading session, and counts them, once it knows that it is stopped.
  function stopIsUnsent(id: string, writes: readonly PendingWrite[]): boolean {
    return writes.some((write) => (write.kind === "start" || write.kind === "stop") && write.readingSessionId === id);
  }
  const counting = createRead<string, Counted>({
    scheduler: ports.scheduler,
    key: computed(() => {
      const id = sessionId.value;
      return id === null || countedSession.value !== id || stopIsUnsent(id, ports.pendingWrites.value) ? null : id;
    }),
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

  function ask(session: string): void {
    if (countedSession.peek() === session) {
      void counting.refresh();
    } else {
      // The new key is asked for.
      countedSession.value = session;
    }
  }

  function tell(session: string): void {
    changes.value += 1;
    if (session === sessionId.peek()) {
      ask(session);
    }
  }

  const ofSession = computed(() => taken.value.filter((photo) => photo.sessionId === sessionId.value));
  const photos = computed(() => ofSession.value.map(shown));
  const pages = computed(() => serverCount.value?.pages ?? countedPages(ofSession.value).length);
  const counted = computed(() => ofSession.value.length > 0 || pages.value > 0);

  function find(id: string): Taken | undefined {
    return taken.peek().find((photo) => photo.id === id);
  }

  function keep({ id, sessionId: session, accountId, takenAt, scaled, outcome }: Taken): void {
    if (scaled !== null) {
      const known = outcome.kind === "sending" ? NOT_SENT : outcome;
      void ports.store.put({ kind: "photo", id, sessionId: session, accountId, takenAt, photo: scaled, outcome: known });
    }
  }

  function change(id: string, changed: Partial<Taken>): void {
    taken.value = taken.peek().map((photo) => (photo.id === id ? { ...photo, ...changed } : photo));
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

  async function read(photo: Taken, scaled: Photo): Promise<StoredOutcome> {
    await ports.flush();
    if (ports.sender.peek() !== photo.accountId || stopIsUnsent(photo.sessionId, ports.pendingWrites.peek())) {
      return NOT_SENT;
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

  function dropRemoval(id: string): void {
    removals.value = removals.peek().filter((other) => other.id !== id);
    void ports.store.delete(id);
  }

  async function sendRemoval(removal: RecordedPhoto): Promise<void> {
    begin(removal.id);
    const signIn = signIns;
    const answer = await ports.api.removeScan(removal.sessionId, removal.id);
    end(removal.id);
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
    dropRemoval(removal.id);
    tell(removal.sessionId);
  }

  function sendRemovals(): void {
    for (const removal of removals.peek()) {
      if (removal.accountId === ports.sender.peek() && !underWay.peek().has(removal.id)) {
        void sendRemoval(removal);
      }
    }
  }

  async function send(photo: Taken, scaled: Photo): Promise<void> {
    begin(photo.id);
    const outcome = await read(photo, scaled);
    end(photo.id);
    if (find(photo.id) === undefined) {
      // Removed while it was read. The core server stored nothing of a photo that it refused,
      // and is told of any other after the answer, or after the lack of one.
      if (outcome.kind === "refused") {
        dropRemoval(photo.id);
      } else {
        sendRemovals();
      }
      return;
    }
    // The core server answers a repeated photo that was removed, as another tab can, with no page.
    if (outcome.kind === "read" && outcome.pages.length === 0) {
      taken.value = taken.peek().filter((other) => other.id !== photo.id);
      void ports.store.delete(photo.id);
      tell(photo.sessionId);
      return;
    }
    // Stored first: the change can delete the record of a photo that shows nowhere.
    keep({ ...photo, outcome });
    change(photo.id, { outcome });
    if (outcome.kind === "read") {
      tell(photo.sessionId);
    }
  }

  // A photo is scaled once, when it is taken, so that what waits on the device is small.
  async function prepare(photo: Taken): Promise<void> {
    const scaled = await ports.photos.scale(photo.image);
    if (find(photo.id) === undefined) {
      return;
    }
    if (scaled === null) {
      change(photo.id, { outcome: { kind: "refused", code: "page_photo_malformed" } });
      return;
    }
    const ready: Taken = { ...photo, scaled, image: imageOf(scaled) };
    change(photo.id, ready);
    keep(ready);
    await send(ready, scaled);
  }

  function resend(photo: Taken): void {
    if (photo.scaled !== null) {
      change(photo.id, { outcome: SENDING });
      void send({ ...photo, outcome: SENDING }, photo.scaled);
    }
  }

  // Also a photo of an earlier reading session: the reader may have started the next one.
  function wake(): void {
    for (const photo of taken.peek()) {
      if (photo.accountId === ports.sender.peek() && canDeliver(photo.outcome)) {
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

  // An answered photo of a reading session that the reader has left shows nowhere. Done leaves a submitted
  // reading session on the device, marked as left.
  effect(() => {
    const account = ports.account.value;
    const session = ports.session.value;
    const current = session.kind === "submitted" && session.left ? null : sessionId.value;
    const left = taken.value.filter(
      (photo) => photo.accountId === account && photo.sessionId !== current && isAnswered(photo.outcome),
    );
    if (left.length > 0) {
      taken.value = taken.peek().filter((photo) => !left.includes(photo));
      for (const photo of left) {
        void ports.store.delete(photo.id);
      }
    }
  });

  /** Put the stored photos and removals before those of this page. */
  function restore(stored: readonly unknown[]): void {
    const held = new Set([...taken.peek(), ...removals.peek()].map(({ id }) => id));
    const restored: Taken[] = [];
    const removed: RecordedPhoto[] = [];
    for (const record of parseStoredPhotos(stored)) {
      if (held.has(record.id)) {
        continue;
      }
      if (record.kind === "removal") {
        removed.push(record);
      } else {
        const { id, sessionId: session, accountId, takenAt, photo, outcome } = record;
        restored.push({ id, sessionId: session, accountId, takenAt, scaled: photo, image: imageOf(photo), outcome });
      }
    }
    removals.value = [...removed, ...removals.peek()];
    // The moments are ISO 8601 in UTC, so they sort as text.
    taken.value = [...restored, ...taken.peek()].sort((one, other) => one.takenAt.localeCompare(other.takenAt));
    if (ready.peek()) {
      wake();
    }
  }

  void ports.store.all().then(restore);

  const unread = computed(() => {
    const account = ports.account.value;
    return taken.value.some((photo) => photo.accountId === account && canDeliver(photo.outcome));
  });

  return {
    unread,
    wake,
    photos,
    changes,
    words: computed(() => serverCount.value?.words ?? wordsOf(countedPages(ofSession.value))),
    pages,
    counted,
    sending: computed(() => ofSession.value.some((photo) => photo.outcome.kind === "sending")),
    waiting: computed(() => {
      const account = ports.account.value;
      return (
        unread.value ||
        removals.value.some((removal) => removal.accountId === account && !underWay.value.has(removal.id))
      );
    }),
    leaveLabel: computed(() => (counted.value ? "scanDoneAction" : "skipScanAction")),
    opened: computed(() => photos.value.find((photo) => photo.id === openedId.value) ?? null),
    open: (id) => {
      openedId.value = id;
    },
    close: () => {
      openedId.value = null;
    },
    add: (image) => {
      const session = sessionId.peek();
      const accountId = ports.account.peek();
      if (session === null || accountId === null) {
        return;
      }
      const takenAt = new Date(ports.clock.now()).toISOString();
      const photo: Taken = {
        id: ports.newId(),
        sessionId: session,
        accountId,
        takenAt,
        image,
        scaled: null,
        outcome: SENDING,
      };
      taken.value = [...taken.peek(), photo];
      void prepare(photo);
    },
    retry: (id) => {
      const photo = find(id);
      if (photo !== undefined && photo.outcome.kind !== "sending") {
        resend(photo);
      }
    },
    remove: (id) => {
      const photo = find(id);
      if (photo === undefined) {
        return;
      }
      openedId.value = null;
      taken.value = taken.peek().filter((other) => other.id !== id);
      // A photo that was never scaled was never sent or stored.
      if (photo.scaled === null) {
        return;
      }
      if (photo.outcome.kind === "refused") {
        void ports.store.delete(id);
        return;
      }
      // One write turns the record into a removal, so a reload neither brings
      // the photo back nor leaves its pages on the core server.
      const removal: RecordedPhoto = { id, sessionId: photo.sessionId, accountId: photo.accountId };
      removals.value = [...removals.peek(), removal];
      void ports.store.put({ kind: "removal", ...removal });
      sendRemovals();
    },
    recount: () => {
      const session = sessionId.peek();
      if (session !== null) {
        ask(session);
      }
    },
  };
}
