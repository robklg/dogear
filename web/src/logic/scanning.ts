// The photos of the pages of a reading session. The device keeps each photo,
// what became of it and each removal in its store, so that a reload loses none.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey } from "../messages";
import { createBackoff } from "./backoff";
import type { DeviceReadingSession, Step } from "./device-record";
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
import { recoveryOf } from "./recovery";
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
  /** The reading sessions with a photo or a removal that waits, or null until the stored photos are read. */
  readonly waitingSessions: ReadonlySignal<ReadonlySet<string> | null>;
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
  /** The reading sessions with a photo or a removal that waits in the store, also of another tab. */
  readonly storedSessions: () => Promise<readonly string[]>;
  /** Forget the photos and removals of a reading session that the reader discarded. */
  readonly discard: (readingSessionId: string) => void;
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
  /** The reading sessions that the reader finishes later: their photos stay. It changes together with `session`. */
  readonly aside: ReadonlySignal<ReadonlySet<string>>;
  /** The reading sessions of which the core server has not confirmed the stop: it takes no photos of them. */
  readonly unstopped: ReadonlySignal<ReadonlySet<string>>;
  /** Send the pending writes now. */
  readonly flush: () => Promise<void>;
  /** Send a reading session again that the core server lacks from this step on. False: the device lacks it too. */
  readonly sendAgain: (readingSessionId: string, from: Step) => boolean;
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

/** Whether another attempt with the same photo can succeed. */
function canDeliver(outcome: Outcome): boolean {
  return (
    outcome.kind === "notSent" ||
    (outcome.kind === "refused" && recoveryOf("scanPages", outcome.code) === "wait")
  );
}

/** The step from which the core server lacks the reading session of a photo that it refused, or null. */
function lackOf(code: RejectionCode): "start" | "stop" | null {
  switch (recoveryOf("scanPages", code)) {
    case "fromStart":
      return "start";
    case "fromStop":
      return "stop";
    case "wait":
    case "edit":
    case "keep":
    case "done":
      return null;
  }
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

  const retry = createBackoff(ports.scheduler);
  // Whether the store has given the photos of an earlier page.
  const restored = signal(false);

  /** Whether the core server may be told of the photo now. */
  function isDue({ accountId, sessionId: session }: RecordedPhoto): boolean {
    return accountId === ports.sender.peek() && !ports.unstopped.peek().has(session);
  }

  // Once no request is under way, one retry waits for all that is due. What
  // waits for a stop or a sign-in is sent when that arrives.
  function planRetry(): void {
    if (underWay.peek().size > 0) {
      return;
    }
    const waits =
      taken.peek().some((photo) => canDeliver(photo.outcome) && isDue(photo)) ||
      removals.peek().some(({ accountId }) => accountId === ports.sender.peek());
    if (waits) {
      retry.later(deliver);
    } else {
      retry.reset();
    }
  }

  const sessionId = computed(() => (ports.session.value.kind === "none" ? null : ports.session.value.id));
  // The reading session whose count is asked for.
  const countedSession = signal<string | null>(null);
  const counting = createRead<string, Counted>({
    scheduler: ports.scheduler,
    key: computed(() => {
      const id = sessionId.value;
      return id === null || countedSession.value !== id || ports.unstopped.value.has(id) ? null : id;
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

  /** Wait until the core server knows the stop, or the attempt to tell it has ended. */
  async function stopSent(session: string): Promise<void> {
    let stopWatching = (): void => undefined;
    const confirmed = new Promise<void>((resolve) => {
      stopWatching = ports.unstopped.subscribe((unstopped) => {
        if (!unstopped.has(session)) {
          resolve();
        }
      });
    });
    await Promise.race([confirmed, ports.flush()]);
    stopWatching();
  }

  async function read(photo: Taken, scaled: Photo): Promise<StoredOutcome> {
    if (ports.unstopped.peek().has(photo.sessionId)) {
      await stopSent(photo.sessionId);
    }
    if (!isDue(photo)) {
      return NOT_SENT;
    }
    const signIn = signIns;
    const answer = await ports.api.scanPages(photo.sessionId, photo.id, scaled, photo.takenAt);
    switch (answer.kind) {
      case "confirmed":
        return { kind: "read", pages: answer.data.pages };
      case "rejected": {
        const lack = lackOf(answer.code);
        // The record of another account does not tell whether the device holds the reading session:
        // the photo is sent again once its own account is back.
        const isAway = ports.account.peek() !== photo.accountId;
        return lack !== null && (isAway || ports.sendAgain(photo.sessionId, lack))
          ? NOT_SENT
          : { kind: "refused", code: answer.code };
      }
      case "notSignedIn":
        expired(signIn);
        return NOT_SENT;
      case "unreachable":
      case "failed":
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
    if (answer.kind === "unreachable" || answer.kind === "failed") {
      planRetry();
      return;
    }
    if (answer.kind === "notSignedIn") {
      expired(signIn);
      // The account may have signed in again since.
      planRetry();
      return;
    }
    // Removed, or refused for a reading session that the core server does not have. A count that
    // was asked for before may still hold the page.
    if (removal.sessionId === sessionId.peek()) {
      counting.update(() => ({ counted: null }));
    }
    dropRemoval(removal.id);
    planRetry();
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
      planRetry();
      return;
    }
    // The core server answers a repeated photo that was removed, as another tab can, with no page.
    if (outcome.kind === "read" && outcome.pages.length === 0) {
      taken.value = taken.peek().filter((other) => other.id !== photo.id);
      void ports.store.delete(photo.id);
      planRetry();
      tell(photo.sessionId);
      return;
    }
    // Stored first: the change can delete the record of a photo that shows nowhere.
    keep({ ...photo, outcome });
    change(photo.id, { outcome });
    planRetry();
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
  function deliver(): void {
    for (const photo of taken.peek()) {
      if (canDeliver(photo.outcome) && isDue(photo)) {
        resend(photo);
      }
    }
    sendRemovals();
  }

  function wake(): void {
    retry.reset();
    deliver();
    void counting.wake();
  }

  // A photo waits for the sign-in and for the stop of its own reading session (DEVICE-009).
  // What was held back is sent when either arrives; the rest waits for its retry.
  let isHeldBack: (photo: RecordedPhoto) => boolean = () => true;
  effect(() => {
    const sender = ports.sender.value;
    const unstopped = ports.unstopped.value;
    const wasHeldBack = isHeldBack;
    isHeldBack = ({ accountId, sessionId: session }) => accountId !== sender || unstopped.has(session);
    for (const photo of taken.peek()) {
      if (canDeliver(photo.outcome) && wasHeldBack(photo) && !isHeldBack(photo)) {
        resend(photo);
      }
    }
    for (const removal of removals.peek()) {
      if (wasHeldBack(removal) && removal.accountId === sender) {
        sendRemovals();
        break;
      }
    }
  });

  // An answered photo of a reading session that the reader has left shows nowhere. Done leaves a submitted
  // reading session on the device, marked as left.
  effect(() => {
    const account = ports.account.value;
    const session = ports.session.value;
    const current = session.kind === "submitted" && session.left ? null : sessionId.value;
    const aside = ports.aside.value;
    const left = taken.value.filter(
      (photo) =>
        photo.accountId === account &&
        photo.sessionId !== current &&
        !aside.has(photo.sessionId) &&
        isAnswered(photo.outcome),
    );
    if (left.length > 0) {
      taken.value = taken.peek().filter((photo) => !left.includes(photo));
      for (const photo of left) {
        void ports.store.delete(photo.id);
      }
    }
  });

  /** Put the stored photos and removals before those of this page. */
  function restore(records: readonly unknown[]): void {
    const held = new Set([...taken.peek(), ...removals.peek()].map(({ id }) => id));
    const stored: Taken[] = [];
    const removed: RecordedPhoto[] = [];
    for (const record of parseStoredPhotos(records)) {
      if (held.has(record.id)) {
        continue;
      }
      if (record.kind === "removal") {
        removed.push(record);
      } else {
        const { id, sessionId: session, accountId, takenAt, photo } = record;
        // A build that did not send a reading session again kept such a refusal as the outcome.
        const isLack = record.outcome.kind === "refused" && lackOf(record.outcome.code) !== null;
        const outcome = isLack ? NOT_SENT : record.outcome;
        stored.push({ id, sessionId: session, accountId, takenAt, scaled: photo, image: imageOf(photo), outcome });
      }
    }
    removals.value = [...removed, ...removals.peek()];
    // The moments are ISO 8601 in UTC, so they sort as text.
    taken.value = [...stored, ...taken.peek()].sort((one, other) => one.takenAt.localeCompare(other.takenAt));
    restored.value = true;
    deliver();
  }

  void ports.store.all().then(restore);

  const unread = computed(() => {
    const account = ports.account.value;
    return taken.value.some((photo) => photo.accountId === account && canDeliver(photo.outcome));
  });

  function discard(session: string): void {
    const isDiscarded = (photo: RecordedPhoto): boolean => photo.sessionId === session;
    const discarded = [...taken.peek(), ...removals.peek()].filter(isDiscarded);
    taken.value = taken.peek().filter((photo) => !isDiscarded(photo));
    removals.value = removals.peek().filter((removal) => !isDiscarded(removal));
    for (const { id } of discarded) {
      void ports.store.delete(id);
    }
  }

  return {
    unread,
    waitingSessions: computed(() =>
      restored.value
        ? new Set([
            ...taken.value.flatMap((photo) => (isAnswered(photo.outcome) ? [] : [photo.sessionId])),
            ...removals.value.map((removal) => removal.sessionId),
          ])
        : null,
    ),
    storedSessions: async () =>
      parseStoredPhotos(await ports.store.all()).flatMap((stored) =>
        stored.kind === "photo" && isAnswered(stored.outcome) ? [] : [stored.sessionId],
      ),
    discard,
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
