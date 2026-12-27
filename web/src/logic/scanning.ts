// The photos of the pages of a reading session. The device keeps each photo,
// what became of it and each removal in its store, so that a reload loses none.
import { computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey, PlainSentence, Sentence } from "../messages";
import { createBackoff } from "./backoff";
import type { DeviceReadingSession, Step } from "./device-record";
import { rejectionMessage } from "./message-keys";
import { askingFor, missingNoticeOf, withGaps, type Gap, type MissingNotice } from "./missing-pages";
import type {
  Clock,
  MissingPlace,
  Photo,
  PhotoPage,
  PhotoPages,
  PhotoScaler,
  PhotoStore,
  PhotoToRetake,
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
  /** The words of the pages that count from it, for the placeholder of the message. Empty until it is read. */
  readonly words: string;
  /** The numbers of the pages that count from it, such as "42–43". Empty until it is read, and where none has one. */
  readonly numbers: string;
  /** What its thumbnail shows, for the placeholders of the message. Null while it is read. */
  readonly tag: MessageKey | null;
  /** The numbers that the tag names: those of `numbers`, or of the pages to take again. */
  readonly tagNumbers: string;
  /** What the details and the accessible name say of its pages, one sentence each. */
  readonly notes: readonly Sentence[];
  /** The numbers of the pages to take again, or null where they are not all known. */
  readonly toRetake: readonly number[] | null;
  /** What its thumbnail is called: a number, the pages where known, and the state. */
  readonly name: MessageKey;
  /** What the details say of its page numbers, or null until it is read and where the number is not certain. */
  readonly pagesLine: MessageKey | null;
  /** Whether it waits for its answer. */
  readonly busy: boolean;
  /** Whether sending the same photo again can succeed. */
  readonly retry: boolean;
  /** Whether the core server gave no pages for it. */
  readonly failed: boolean;
  /** Why it is better taken again, or null. */
  readonly mark: MessageKey | null;
  /** The picture as it is sent, or null until it is scaled and where the browser cannot read it. */
  readonly image: Blob | null;
}

/** A sentence about the photos. */
export type CameraNote = PlainSentence;

/** That photos are better taken again. */
export type RetakeNotice = PlainSentence;

/** The most pages that a notice names by their numbers. */
const MOST_NAMED = 4;

/** What the row of photos holds: a photo, or a place where pages are missing. */
export type StripItem =
  { readonly kind: "photo"; readonly photo: PagePhoto } | { readonly kind: "gap"; readonly gap: Gap };

export interface Scanning {
  /** The photos, with a gap wherever pages are missing. */
  readonly strip: ReadonlySignal<readonly StripItem[]>;
  /** The gap that the reader looks at, or null. */
  readonly openedGap: ReadonlySignal<Gap | null>;
  /** What the camera asks for: the photo that is taken again or the missing pages, else null. */
  readonly viewfinderNote: ReadonlySignal<Sentence | null>;
  /** Take the next photo of the missing pages of a gap. */
  readonly takeMissing: (gapId: string) => void;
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
  /** What to say while a photo is marked, or null. */
  readonly retakeNotice: ReadonlySignal<RetakeNotice | null>;
  /** What to say of the pages that no photo shows, once every photo has its answer, or null. */
  readonly missingNotice: ReadonlySignal<MissingNotice | null>;
  /** What the camera says below its picture: a photo to take again comes before the missing pages. */
  readonly cameraNote: ReadonlySignal<CameraNote | null>;
  /** The missing pages that the reader may call fine: none while a photo is marked. */
  readonly missingToAccept: ReadonlySignal<readonly MissingPlace[] | null>;
  /** The photo in place of which the next one is taken, or null. */
  readonly retaking: ReadonlySignal<PagePhoto | null>;
  /** Take the next photo in place of this one. */
  readonly retake: (id: string) => void;
  /** Take the next photo as any other. */
  readonly stopRetaking: () => void;
  /** Keep a marked photo as it is: its mark goes for good. */
  readonly accept: (id: string) => void;
  /**
   * Take a photo, in place of the one that is taken again. What it returns adds
   * the picture once it is encoded, whatever the reader did since. Null, when
   * the camera gave no picture: the photo is still to be taken again.
   */
  readonly shutter: () => (image: Blob | null) => void;
  /** Add a picture that is there already. */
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
  // `image` is the original until it is scaled.
  /** The photo as it is sent and stored. Null until it is scaled, and when it cannot be. */
  readonly scaled: Photo | null;
  readonly outcome: Outcome;
  /** The photo that it was taken in place of, or null. */
  readonly retakeOf: string | null;
  /** Whether the reader said that it needs no retake. */
  readonly isFine: boolean;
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

/**
 * The page number of each page of a photo, or null. A page that prints none has
 * the number before or after that of the page beside it.
 */
export function numbersOf(pages: readonly ScannedPage[]): readonly (number | null)[] {
  const place = pages.findIndex((page) => page.number !== undefined);
  const printed = pages[place]?.number;
  return pages.map((page, index) => {
    const number = printed === undefined ? 0 : (page.number ?? printed + index - place);
    return number > 0 ? number : null;
  });
}

const REASONS: Readonly<Record<PhotoToRetake["reason"], MessageKey>> = {
  cut_off: "retakeCutOff",
  unreadable: "retakeUnreadable",
};

const PAGE_REASONS: Readonly<Record<PhotoToRetake["reason"], MessageKey>> = {
  cut_off: "retakeCutOffPage",
  unreadable: "retakeUnreadablePage",
};

/** A page of a photo as the reader is told of it. */
interface SeenPage {
  /** The number that the core server tells, or the one of the photo while it tells nothing of the photo. */
  readonly number: number | null;
  /** Whether a number was read on the photo, right or wrong. */
  readonly showsNumber: boolean;
  readonly words: number;
  /** Whether the passage takes the page from this photo. */
  readonly isGiven: boolean;
  /** Whether another photo gives the page with this number. Of a page without a number it is taken so. */
  readonly isGivenElsewhere: boolean;
  readonly reason: PhotoToRetake["reason"] | undefined;
  /** How a sentence names it. */
  readonly name: PlainSentence;
}

/** How a page is named: by its number, and else by where it lies on the photo. */
function pageName(number: number | null, index: number, pages: number): PlainSentence {
  if (number !== null) {
    return { message: "pageNumbered", values: { numbers: String(number) } };
  }
  return { message: pages === 1 ? "pageOnly" : index === 0 ? "pageLeft" : "pageRight", values: {} };
}

/** The pages of a photo. An entry of the core server with another number of pages is not of this photo. */
function seenPages(
  pages: readonly ScannedPage[],
  entry: readonly PhotoPage[] | undefined,
  elsewhere: ReadonlySet<number>,
): readonly SeenPage[] {
  const known = entry?.length === pages.length ? entry : undefined;
  const own = numbersOf(pages);
  return pages.map((page, index) => {
    // The number that was read on the photo can be wrong, so the core server names the page where it tells of it.
    const number = (known === undefined ? own[index] : known[index]?.number) ?? null;
    return {
      number,
      showsNumber: page.number !== undefined,
      words: page.words,
      isGiven: known?.[index]?.given ?? true,
      isGivenElsewhere: number === null || elsewhere.has(number),
      reason: known?.[index]?.reason,
      name: pageName(number, index, pages.length),
    };
  });
}

/** The numbers of the pages that the other photos give. */
function givenElsewhere(given: ReadonlyMap<string, readonly PhotoPage[]>, photo: string): ReadonlySet<number> {
  return new Set(
    [...given].flatMap(([id, pages]) =>
      id === photo ? [] : pages.flatMap((page) => (page.given ? (page.number ?? []) : [])),
    ),
  );
}

/** A sentence that names a page. */
function sentenceOfPage(message: MessageKey, page: PlainSentence): Sentence {
  return { message, values: {}, page };
}

function joined(numbers: readonly (number | null)[]): string {
  return numbers.filter((number) => number !== null).join("–");
}

/** Where only some pages of a photo count: which ones, and that a better photo shows each other one. */
function givenNotes(pages: readonly SeenPage[]): readonly Sentence[] {
  const given = pages.filter((page) => page.isGiven);
  if (given.length === 0 || given.length === pages.length) {
    return [];
  }
  // A page that this photo gives in another place, as two pages that are joined as one, has no better photo.
  // Nor has a page whose number the core server took from the page beside it, where no photo gives that page.
  const better = pages.filter(
    (page) =>
      !page.isGiven &&
      page.isGivenElsewhere &&
      (page.number === null || !given.some((other) => other.number === page.number)),
  );
  return [
    ...given.map((page) => sentenceOfPage("photoUsesPage", page.name)),
    ...better.map((page) => sentenceOfPage("betterPhotoOfPage", page.name)),
  ];
}

/** The mark of a photo that is better taken again, with the pages that are meant. */
function withMark(
  photo: PagePhoto,
  pages: readonly SeenPage[],
  reason: PhotoToRetake["reason"] | undefined,
): PagePhoto {
  if (reason === undefined) {
    return photo;
  }
  const bad = pages.filter((page) => page.reason !== undefined);
  const numbers = bad.flatMap((page) => page.number ?? []);
  const toRetake = bad.length > 0 && numbers.length === bad.length ? numbers : null;
  const reasons: readonly Sentence[] =
    bad.length === 0
      ? [{ message: REASONS[reason], values: {} }]
      : bad.map((page) => sentenceOfPage(PAGE_REASONS[page.reason ?? reason], page.name));
  return {
    ...photo,
    tag: toRetake === null ? "retakeTag" : "retakeTagPages",
    tagNumbers: joined(toRetake ?? []),
    toRetake,
    mark: REASONS[reason],
    notes: [...photo.notes, ...reasons],
  };
}

/** A photo that was read, of which no page counts. */
function asNotUsed(photo: PagePhoto): PagePhoto {
  return { ...photo, tag: "unusedTag", message: "photoNotUsed", notes: [] };
}

function shown({ id, image, scaled, outcome }: Taken, index: number, pages: readonly SeenPage[]): PagePhoto {
  const unread = {
    id,
    image: scaled === null ? null : image,
    nth: String(index + 1),
    words: "",
    numbers: "",
    tag: null,
    tagNumbers: "",
    notes: [],
    toRetake: null,
    name: "photoName",
    pagesLine: null,
    busy: false,
    mark: null,
  } as const;
  const failed = { ...unread, tag: "failedTag", failed: true } as const;
  switch (outcome.kind) {
    case "sending":
      return { ...unread, message: "pageSending", busy: true, retry: false, failed: false };
    case "read": {
      const given = pages.filter((page) => page.isGiven);
      const counting = given.length === 0 ? pages : given;
      const numbers = joined(counting.map((page) => page.number));
      const numbered = numbers !== "";
      return {
        ...unread,
        message: "pageRead",
        words: String(counting.reduce((sum, page) => sum + page.words, 0)),
        numbers,
        tag: numbered ? "pageTag" : "wordsTag",
        tagNumbers: numbers,
        notes: givenNotes(pages),
        name: numbered ? "photoNamePages" : "photoName",
        // A number that was read and is not told may be printed, so nothing is said of it.
        pagesLine: numbered ? "photoPages" : counting.some((page) => page.showsNumber) ? null : "noPageNumber",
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

/** What the core server says of the photos of the reading session. */
interface Counted {
  /** Null while it counts no page. */
  readonly counted: Count | null;
  readonly toRetake: readonly PhotoToRetake[];
  readonly notUsed: readonly string[];
  readonly missing: readonly MissingPlace[];
  readonly given: readonly PhotoPages[];
}

function countedBy(recorded: RecordedReadingSession): Counted {
  const { wordsRead, pagesRead, photosToRetake = [], photosNotUsed = [] } = recorded;
  const { missingPages = [], missingBetweenPhotos = [], photoPages = [] } = recorded;
  const counts = wordsRead === undefined || pagesRead === undefined;
  return {
    counted: counts ? null : { words: wordsRead, pages: pagesRead },
    toRetake: photosToRetake,
    notUsed: photosNotUsed,
    missing: [...missingPages, ...missingBetweenPhotos],
    given: photoPages,
  };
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
  const isRemoving = computed(() => removals.value.some((removal) => removal.sessionId === sessionId.value));
  const serverCount = computed(() => {
    return isRemoving.value || counting.state.value.kind === "unreachable" ? null : (counting.value.value?.counted ?? null);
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
  // The marks of the core server stay while it cannot be asked. Whether a retake that has no answer
  // yet is any better is not known, so its photo is not marked meanwhile. A photo that is not read
  // shows that, also when the core server has it and only the answer was lost.
  const marks = computed(() => {
    const isHidden = new Set(
      ofSession.value.flatMap(({ id, isFine, retakeOf, outcome }) => [
        ...(isFine || outcome.kind !== "read" ? [id] : []),
        ...(retakeOf === null || isAnswered(outcome) ? [] : [retakeOf]),
      ]),
    );
    const named = counting.value.value?.toRetake ?? [];
    return new Map(named.flatMap(({ scanId, reason }) => (isHidden.has(scanId) ? [] : [[scanId, reason] as const])));
  });
  // The photo that a reader removes may be the better one, so no photo is said to be unused meanwhile.
  const notUsed = computed(() => new Set(isRemoving.value ? [] : counting.value.value?.notUsed));
  // Nor which page a photo gives: the removed photo may have given the better one.
  const given = computed(
    () => new Map((isRemoving.value ? [] : (counting.value.value?.given ?? [])).map((of) => [of.scanId, of.pages])),
  );
  const photos = computed(() =>
    ofSession.value.map((photo, index) => {
      const pages =
        photo.outcome.kind === "read"
          ? seenPages(photo.outcome.pages, given.value.get(photo.id), givenElsewhere(given.value, photo.id))
          : [];
      const view = shown(photo, index, pages);
      return photo.outcome.kind === "read" && notUsed.value.has(photo.id)
        ? asNotUsed(view)
        : withMark(view, pages, marks.value.get(photo.id));
    }),
  );
  // A photo that is on its way or is removed may be the missing page. What the core server named stays
  // while it cannot be asked.
  const isUnsettled = computed(() => isRemoving.value || ofSession.value.some(({ outcome }) => !isAnswered(outcome)));
  const missingNotice = computed(() => {
    const session = ports.session.value;
    if (isUnsettled.value || session.kind !== "awaitingSummary") {
      return null;
    }
    const { fineMissing = [], fineBetweenPhotos = [] } = session;
    return missingNoticeOf(counting.value.value?.missing ?? [], [...fineMissing, ...fineBetweenPhotos]);
  });
  // The pages to take again by their numbers, in the order of the book and each once. Empty where a
  // page has no number, or there are too many to name.
  const retakePages = computed<readonly number[]>(() => {
    const marked = photos.value.filter((photo) => photo.mark !== null);
    if (!marked.every((photo) => photo.toRetake !== null)) {
      return [];
    }
    const numbers = new Set(marked.flatMap((photo) => photo.toRetake ?? []));
    return numbers.size > MOST_NAMED ? [] : [...numbers].sort((one, other) => one - other);
  });
  const retakeNotice = computed<RetakeNotice | null>(() => {
    const count = photos.value.filter((photo) => photo.mark !== null).length;
    if (count === 0) {
      return null;
    }
    const pages = retakePages.value;
    if (pages.length === 0) {
      return { message: count === 1 ? "retakeOne" : "retakeSome", values: { count: String(count) } };
    }
    return { message: pages.length === 1 ? "retakeOnePage" : "retakeSomePages", values: { numbers: pages.join(", ") } };
  });
  const cameraNote = computed<CameraNote | null>(() => {
    const notice = retakeNotice.value;
    if (notice === null) {
      return missingNotice.value;
    }
    const pages = retakePages.value;
    return pages.length === 0
      ? { message: "retakeHint", values: {} }
      : { message: pages.length === 1 ? "retakeHintPage" : "retakeHintPages", values: notice.values };
  });
  const missingToAccept = computed(() =>
    retakeNotice.value === null ? (missingNotice.value?.places ?? null) : null,
  );
  // The gaps go and come with the sentence that names them.
  const strip = computed<readonly StripItem[]>(() => {
    const byId = new Map(photos.value.map((photo) => [photo.id, photo]));
    const placed = ofSession.value.map(({ id, outcome }) => ({
      id,
      numbers: outcome.kind === "read" ? numbersOf(outcome.pages).filter((number) => number !== null) : [],
      isUsed: !notUsed.value.has(id),
    }));
    return withGaps(placed, missingNotice.value?.places ?? []).flatMap((item): StripItem[] => {
      if (typeof item !== "string") {
        return [{ kind: "gap", gap: item }];
      }
      const photo = byId.get(item);
      return photo === undefined ? [] : [{ kind: "photo", photo }];
    });
  });
  const retakingId = signal<string | null>(null);
  const retaking = computed(() => photos.value.find((photo) => photo.id === retakingId.value) ?? null);
  // The missing pages that the next photo is asked for.
  const wanted = signal<MissingPlace | null>(null);
  const viewfinderNote = computed<Sentence | null>(() => {
    const again = retaking.value;
    if (again !== null) {
      return again.toRetake === null
        ? { message: "retakeNote", values: { number: again.nth } }
        : sentenceOfPage("retakeNotePage", { message: "pageNumbered", values: { numbers: again.tagNumbers } });
    }
    return wanted.value === null ? null : askingFor(wanted.value);
  });
  const pages = computed(() => serverCount.value?.pages ?? countedPages(ofSession.value).length);
  const counted = computed(() => ofSession.value.length > 0 || pages.value > 0);

  function find(id: string): Taken | undefined {
    return taken.peek().find((photo) => photo.id === id);
  }

  function keep({ id, sessionId: session, accountId, takenAt, scaled, outcome, retakeOf, isFine }: Taken): void {
    if (scaled !== null) {
      void ports.store.put({
        kind: "photo",
        id,
        sessionId: session,
        accountId,
        takenAt,
        photo: scaled,
        outcome: outcome.kind === "sending" ? NOT_SENT : outcome,
        ...(retakeOf === null ? {} : { retakeOf }),
        ...(isFine ? { isFine } : {}),
      });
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
    const answer = await ports.api.scanPages(
      photo.sessionId,
      photo.id,
      scaled,
      photo.takenAt,
      photo.retakeOf ?? undefined,
    );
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
      counting.update((known) => ({
        counted: null,
        toRetake: known?.toRetake ?? [],
        notUsed: [],
        missing: [],
        given: [],
      }));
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
    const current = find(photo.id);
    if (current === undefined) {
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
    keep({ ...current, outcome });
    change(photo.id, { outcome });
    planRetry();
    if (outcome.kind === "read") {
      forgetAnswered(photo);
      tell(photo.sessionId);
    }
  }

  /**
   * What a photo that was read may have answered, until the core server is asked again: the mark
   * that its retake answers, and the missing pages. It names what still stands.
   */
  function forgetAnswered({ sessionId: session, retakeOf }: Taken): void {
    const known = counting.value.peek();
    if (known === null || session !== sessionId.peek()) {
      return;
    }
    const toRetake = known.toRetake.filter(({ scanId }) => scanId !== retakeOf);
    counting.update(() => ({ ...known, toRetake, missing: [] }));
  }

  // A photo is scaled once, when it is taken, so that what waits on the device is small.
  async function prepare(photo: Taken): Promise<void> {
    // One that was removed while it waited for its turn.
    if (find(photo.id) === undefined) {
      return;
    }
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
    // The next photo does not wait for the answer.
    void send(ready, scaled);
  }

  // Ends when the photo that is being scaled is. Several large photos that are decoded at once
  // can end the page on a phone.
  let scaling = Promise.resolve();

  async function prepareInTurn(photo: Taken): Promise<void> {
    const before = scaling;
    let done = (): void => undefined;
    scaling = new Promise((resolve) => {
      done = resolve;
    });
    await before;
    try {
      await prepare(photo);
    } finally {
      done();
    }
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
        stored.push({
          id,
          sessionId: session,
          accountId,
          takenAt,
          scaled: photo,
          image: imageOf(photo),
          outcome,
          retakeOf: record.retakeOf ?? null,
          isFine: record.isFine ?? false,
        });
      }
    }
    removals.value = [...removed, ...removals.peek()];
    // The moments are ISO 8601 in UTC, so they sort as text.
    taken.value = [...stored, ...taken.peek()].sort((one, other) => one.takenAt.localeCompare(other.takenAt));
    restored.value = true;
    deliver();
  }

  void ports.store.all().then(restore);

  function add(image: Blob, original: Taken | undefined): void {
    const session = sessionId.peek();
    const accountId = ports.account.peek();
    if (session === null || accountId === null) {
      return;
    }
    // Later than every photo of the reading session on the device, so that several that are chosen at once
    // keep their order, and a retake replaces its photo also when the clock of the device went back.
    const earliest = taken
      .peek()
      .reduce((latest, other) => (other.sessionId === session ? Math.max(latest, Date.parse(other.takenAt) + 1) : latest), 0);
    const takenAt = new Date(Math.max(ports.clock.now(), earliest)).toISOString();
    const photo: Taken = {
      id: ports.newId(),
      sessionId: session,
      accountId,
      takenAt,
      image,
      scaled: null,
      outcome: SENDING,
      retakeOf: original?.id ?? null,
      isFine: false,
    };
    taken.value = [...taken.peek(), photo];
    void prepareInTurn(photo);
  }

  // Counts how often the reader chose or ended a retake, so that a late answer of the camera undoes no choice.
  let choices = 0;

  function chooseRetake(id: string | null): void {
    choices += 1;
    retakingId.value = id;
    wanted.value = null;
  }

  function shutter(): (image: Blob | null) => void {
    const again = retaking.peek();
    const original = again === null ? undefined : find(again.id);
    const asked = wanted.peek();
    chooseRetake(null);
    const mine = choices;
    return (image) => {
      if (image !== null) {
        add(image, original);
      } else if (mine === choices) {
        retakingId.value = original?.id ?? null;
        wanted.value = asked;
      }
    };
  }

  const gaps = computed(() => strip.value.flatMap((item) => (item.kind === "gap" ? [item.gap] : [])));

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
      chooseRetake(null);
      openedId.value = id;
    },
    close: () => {
      openedId.value = null;
    },
    retakeNotice,
    missingNotice,
    cameraNote,
    missingToAccept,
    strip,
    openedGap: computed(() => gaps.value.find((gap) => gap.id === openedId.value) ?? null),
    viewfinderNote,
    takeMissing: (gapId) => {
      const gap = gaps.peek().find(({ id }) => id === gapId);
      openedId.value = null;
      chooseRetake(null);
      wanted.value = gap?.place ?? null;
    },
    retaking,
    retake: (id) => {
      openedId.value = null;
      chooseRetake(id);
    },
    stopRetaking: () => {
      chooseRetake(null);
    },
    accept: (id) => {
      const photo = find(id);
      openedId.value = null;
      if (photo !== undefined) {
        keep({ ...photo, isFine: true });
        change(id, { isFine: true });
      }
    },
    shutter,
    add: (image) => {
      shutter()(image);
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
