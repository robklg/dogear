// The photos of the pages of a reading session. The device keeps each photo,
// what became of it and each removal in its store, so that a reload loses none.
import { batch, computed, effect, signal, type ReadonlySignal } from "@preact/signals";

import type { MessageKey, PlainSentence, Sentence } from "../messages";
import { createBackoff } from "./backoff";
import type { DeviceReadingSession, Step } from "./device-record";
import { askingFor, missingNoticeOf, withGaps, type Gap, type MissingNotice } from "./missing-pages";
import { isReadUpright, TURNING } from "./orientation";
import { WHOLE } from "./photo-part";
import { lastPageOf, numbersOf, orderedPhoto, photoView, type PagePhoto } from "./photo-view";
import type {
  Clock,
  MissingPlace,
  Photo,
  PhotoPages,
  PhotoPart,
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
  StoredPhoto,
  UuidSource,
} from "./ports";
import { canStillBeMarked } from "./provisional";
import { createRead } from "./read";
import { recoveryOf } from "./recovery";
import { createSelecting, type Selecting, type Source } from "./selecting";
import { parseStoredPhotos } from "./stored-photos";
import {
  byMoment,
  canDeliver,
  goneWith,
  handedOn,
  hiddenBy,
  imageOf,
  insertedAfter,
  inThumbnails,
  isAnswered,
  isRefusedForGood,
  mayBeHeld,
  neededBy,
  NOT_SENT,
  passedOn,
  placeOf,
  recordOf,
  replacementOf,
  SENDING,
  turnDue,
  turnedPhoto,
  type Taken,
} from "./taken";

export { numbersOf, type PagePhoto };

/** A sentence about the photos. */
export type CameraNote = PlainSentence;

/** That photos are better taken again or have to be turned. */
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
  /** Whether the stored photos are read and no first count is awaited, so that `counted` can be relied on. */
  readonly settled: ReadonlySignal<boolean>;
  /** The highest page number read in the reading session, or null while there is none or a photo or removal waits. */
  readonly lastPage: ReadonlySignal<number | null>;
  /** The thumbnails of the photos that the store held, so of photos that were taken before the app started. */
  readonly fromStore: ReadonlySignal<ReadonlySet<string>>;
  /** Keep that the camera asked for the photo of this thumbnail. */
  readonly markAsked: (thumbnailId: string) => void;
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
  /** The part of a photo that the reader selects. */
  readonly selecting: Selecting;
  readonly open: (id: string) => void;
  readonly close: () => void;
  /** What to say while a photo is marked, or null. */
  readonly retakeNotice: ReadonlySignal<RetakeNotice | null>;
  /** What to say of the pages that no photo shows, once every photo has its answer, or null. */
  readonly missingNotice: ReadonlySignal<MissingNotice | null>;
  /** What the camera says below its picture: a photo to turn or to take again comes before the missing pages. */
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
  /** Whether the app turns photos by itself. */
  readonly turning?: typeof TURNING;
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

function wordsOf(pages: readonly ScannedPage[]): number {
  return pages.reduce((sum, page) => sum + page.words, 0);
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
  /** How often the core server had gained or lost pages when this was asked for. */
  readonly at: number;
}

/** What a read photo waits for until its marks are known. */
interface AwaitedMarks {
  /** The count from which on they are known. */
  readonly from: number;
  /** Whether a request on the way to them got no answer: it is then not being read, also during the next attempt. */
  readonly isUnanswered: boolean;
}

function countedBy(recorded: RecordedReadingSession, at: number): Counted {
  const { wordsRead, pagesRead, photosToRetake = [], photosNotUsed = [] } = recorded;
  const { missingPages = [], missingBetweenPhotos = [], photoPages = [] } = recorded;
  const counts = wordsRead === undefined || pagesRead === undefined;
  return {
    counted: counts ? null : { words: wordsRead, pages: pagesRead },
    toRetake: photosToRetake,
    notUsed: photosNotUsed,
    missing: [...missingPages, ...missingBetweenPhotos],
    given: photoPages,
    at,
  };
}

/** The pages that the photos show, a numbered page once. */
function countedPages(taken: readonly Taken[]): readonly ScannedPage[] {
  const read = taken.flatMap(({ outcome }) => (outcome.kind === "read" ? outcome.pages : []));
  const numbered = new Map(read.flatMap((page) => (page.number === undefined ? [] : [[page.number, page] as const])));
  return [...numbered.values(), ...read.filter((page) => page.number === undefined)];
}

/** A stored photo as this page holds it. */
function takenOf(record: Extract<StoredPhoto, { kind: "photo" }>): Taken {
  const { id, sessionId: session, accountId, takenAt, photo } = record;
  // A build that did not send a reading session again kept such a refusal as the outcome.
  const isLack = record.outcome.kind === "refused" && lackOf(record.outcome.code) !== null;
  return {
    id,
    sessionId: session,
    accountId,
    takenAt,
    scaled: photo,
    image: imageOf(photo),
    outcome: isLack ? NOT_SENT : record.outcome,
    retakeOf: record.retakeOf ?? null,
    isFine: record.isFine ?? false,
    // A build without the mark stored a retake without it.
    isAsked: record.asked ?? record.retakeOf !== undefined,
    part: record.part ?? null,
    replaces: record.replaces ?? null,
    supersedes: null,
    turning: record.turning ?? null,
    thumbnailId: id,
  };
}

export function createScanning(ports: ScanningPorts): Scanning {
  const taken = signal<readonly Taken[]>([]);
  const changes = signal(0);
  // The thumbnail or the gap that the reader looks at.
  const openedId = signal<string | null>(null);
  // The photos that the reader removed or replaced, until the core server has answered for each.
  const removals = signal<readonly RecordedPhoto[]>([]);
  // The removals of refused photos, as far as this page knows them. Such a photo gave no page, so its removal
  // changes no count. The answer to a photo can come after its removal is recorded.
  const pageless = signal<ReadonlySet<string>>(new Set());
  // The removals that got no answer at least once.
  const unanswered = new Set<string>();
  // The removals whose photo this page can no longer tell the replacement of: those from the store, and those
  // from before the shown reading session was opened.
  const unlinked = signal<ReadonlySet<string>>(new Set());
  // The photos and removals of which a request is under way.
  const underWay = signal<ReadonlySet<string>>(new Set());
  const turningMode = ports.turning ?? TURNING;

  function begin(id: string): void {
    underWay.value = new Set([...underWay.peek(), id]);
  }

  function end(id: string): void {
    underWay.value = new Set([...underWay.peek()].filter((other) => other !== id));
  }

  const retry = createBackoff(ports.scheduler);
  // Whether the store has given the photos of an earlier page.
  const restored = signal(false);
  const fromStore = signal<ReadonlySet<string>>(new Set());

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
      const at = changes.peek();
      const answer = await ports.api.getReadingSession(id);
      if (answer.kind !== "confirmed" && answer.kind !== "rejected") {
        // A photo that was answered after this count was asked for has its own count to come.
        const marks = [...unjudged.peek()].map(
          ([photo, awaited]) => [photo, awaited.from <= at ? { ...awaited, isUnanswered: true } : awaited] as const,
        );
        unjudged.value = new Map(marks);
      }
      return answer.kind === "confirmed" ? { kind: "confirmed", data: countedBy(answer.data, at) } : answer;
    },
    onNotSignedIn: ports.onNotSignedIn,
  });
  /** The removals of the shown reading session after which its count and marks can be others. */
  const pending = computed(() =>
    removals.value.filter((removal) => removal.sessionId === sessionId.value && !pageless.value.has(removal.id)),
  );
  // The count of the core server, unless it may still hold a removed page or cannot be asked.
  const isRemoving = computed(() => pending.value.length > 0);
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

  // The photos that show: one that another takes the place of shows again when that one is refused.
  const ofSession = computed(() => {
    const hidden = hiddenBy(taken.value);
    return taken.value.filter((photo) => photo.sessionId === sessionId.value && !hidden.has(photo.id));
  });
  // The read photos of the shown reading session that wait for their marks.
  const unjudged = signal<ReadonlyMap<string, AwaitedMarks>>(new Map());
  const countedAt = computed(() => counting.value.value?.at ?? -1);

  /**
   * Whether a count that was made at this moment does not tell the marks yet. While a photo is still to be removed, such
   * as one that the new photo replaced, a count may judge that one.
   */
  function isToCome({ from }: AwaitedMarks, at: number): boolean {
    return from > at || isRemoving.value;
  }

  // The count from which on the marks of a photo without an entry are known.
  const judgedFrom = signal(0);
  // A photo without an entry may have replaced an unlinked removal.
  const isUnlinkedPending = computed(() => pending.value.some(({ id }) => unlinked.value.has(id)));
  effect(() => {
    // Another reading session, which this reads, unlinks the removals anew.
    const shown = sessionId.value;
    const before = removals.peek().filter((removal) => removal.sessionId === shown);
    unlinked.value = new Set(before.map(({ id }) => id));
  });

  // An entry that is reached goes, so that a later loss of the count does not veil its photo again.
  effect(() => {
    const at = countedAt.value;
    const shown = sessionId.value;
    const held = new Set(taken.value.flatMap((photo) => (photo.sessionId === shown ? [photo.id] : [])));
    const kept = [...unjudged.value].filter(([id, marks]) => isToCome(marks, at) && held.has(id));
    if (kept.length < unjudged.value.size) {
      unjudged.value = new Map(kept);
    }
  });

  /** Before the answer of a photo is told: its marks come with the count that is asked for after it. */
  function awaitMarks({ id, sessionId: session }: Taken): void {
    if (session === sessionId.peek()) {
      // A request on the way to them can have failed already, or cannot be made now.
      const isUnanswered = ports.sender.peek() === null || pending.peek().some((removal) => unanswered.has(removal.id));
      unjudged.value = new Map([...unjudged.peek(), [id, { from: changes.peek() + 1, isUnanswered }]]);
    }
  }

  function amendAwaited(changed: Partial<AwaitedMarks>): void {
    unjudged.value = new Map([...unjudged.peek()].map(([id, marks]) => [id, { ...marks, ...changed }]));
  }

  // The end of the sign-in cuts off each request for marks.
  effect(() => {
    if (ports.sender.value === null) {
      amendAwaited({ isUnanswered: true });
    }
  });

  // Whether the count that brings the marks can be asked for.
  const canCount = computed(() => {
    const id = sessionId.value;
    const isAsked = id !== null && countedSession.value === id && !ports.unstopped.value.has(id);
    return isAsked && ports.sender.value !== null;
  });

  /** Whether the marks of a read photo are still to come. A count that is refused brings none. */
  function lacksMarks(id: string): boolean {
    const marks = unjudged.value.get(id);
    const at = countedAt.value;
    // Before the first count, `at` is below every count.
    const isAwaiting = marks === undefined ? at < judgedFrom.value || isUnlinkedPending.value : isToCome(marks, at);
    return isAwaiting && counting.state.value.kind !== "refused";
  }

  // The read photos whose marks are not known, and among them those of which they are on their way.
  const unmarked = computed(
    () => new Set(ofSession.value.flatMap(({ id, outcome }) => (outcome.kind === "read" && lacksMarks(id) ? [id] : []))),
  );
  const beingRead = computed(
    () => new Set([...unmarked.value].filter((id) => unjudged.value.get(id)?.isUnanswered === false && canCount.value)),
  );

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
  // The photos that can still get a mark: those whose own marks are not on their way, and those that a photo
  // which is not known yet can change.
  const provisional = computed(() => {
    const ordered = ofSession.value.map((photo) =>
      orderedPhoto(photo, {
        entry: given.value.get(photo.id),
        isUsed: !notUsed.value.has(photo.id),
        isKnown: isAnswered(photo.outcome) && !unmarked.value.has(photo.id),
      }),
    );
    return new Set([...unmarked.value, ...canStillBeMarked(ordered)]);
  });
  const photos = computed(() => {
    const judged = {
      given: given.value,
      notUsed: notUsed.value,
      marks: marks.value,
      beingRead: beingRead.value,
      provisional: provisional.value,
    };
    return ofSession.value.map((photo, index) => photoView(photo, index, judged));
  });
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
  const toTurn = computed(() => photos.value.filter((photo) => photo.turn !== null).length);
  const retakeNotice = computed<RetakeNotice | null>(() => {
    if (toTurn.value > 0) {
      return { message: toTurn.value === 1 ? "turnOne" : "turnSome", values: { count: String(toTurn.value) } };
    }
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
    if (toTurn.value > 0) {
      return { message: "turnHint", values: {} };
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
  const retaking = computed(() => photos.value.find((photo) => photo.thumbnailId === retakingId.value) ?? null);
  // The missing pages that the next photo is asked for.
  const wanted = signal<MissingPlace | null>(null);
  const viewfinderNote = computed<Sentence | null>(() => {
    const again = retaking.value;
    if (again !== null) {
      return again.toRetake === null
        ? { message: "retakeNote", values: { number: again.nth } }
        : {
            message: "retakeNotePage",
            values: {},
            page: { message: "pageNumbered", values: { numbers: again.tagNumbers } },
          };
    }
    return wanted.value === null ? null : askingFor(wanted.value);
  });
  // A photo that is on its way holds one page or two, so the page after it is not known. Before the stored photos
  // are read, one of them may be on its way.
  const lastPage = computed(() => (isUnsettled.value || !restored.value ? null : lastPageOf(given.value, ofSession.value)));
  const settled = computed(() => restored.value && counting.state.value.kind !== "loading");
  const pages = computed(() => serverCount.value?.pages ?? countedPages(ofSession.value).length);
  const counted = computed(() => ofSession.value.length > 0 || pages.value > 0);

  function find(id: string): Taken | undefined {
    return taken.peek().find((photo) => photo.id === id);
  }

  function thumbnailOf(id: string): string {
    return find(id)?.thumbnailId ?? id;
  }

  function keep(photo: Taken): void {
    const record = recordOf(photo);
    if (record !== null) {
      void ports.store.put(record);
    }
  }

  /**
   * Take these as the photos of the page. Each turn that is due with them is made in the same moment, so nothing
   * seems to be done while one is due. Every change of the photos goes through here.
   */
  function show(photos: readonly Taken[]): void {
    let all = photos;
    const made: Taken[] = [];
    for (const photo of turningMode === "itself" ? photos : []) {
      const turned = turnedPhoto(photo, all, ports.newId);
      if (turned !== null) {
        all = insertedAfter(all, photo.id, turned);
        made.push(turned);
      }
    }
    taken.value = all;
    for (const turned of made) {
      void prepareInTurn(turned);
    }
  }

  function change(id: string, changed: Partial<Taken>): void {
    show(taken.peek().map((photo) => (photo.id === id ? { ...photo, ...changed } : photo)));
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
    // Deleted first: the change asks the store which reading sessions still wait.
    void ports.store.delete(id);
    removals.value = removals.peek().filter((other) => other.id !== id);
  }

  async function sendRemoval(removal: RecordedPhoto): Promise<void> {
    begin(removal.id);
    const signIn = signIns;
    const answer = await ports.api.removeScan(removal.sessionId, removal.id);
    end(removal.id);
    if (answer.kind !== "confirmed" && answer.kind !== "rejected") {
      unanswered.add(removal.id);
      if (!pageless.peek().has(removal.id) && removal.sessionId === sessionId.peek()) {
        amendAwaited({ isUnanswered: true });
      }
    }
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
    const tookPages = !pageless.peek().has(removal.id);
    if (tookPages && removal.sessionId === sessionId.peek()) {
      counting.update((known) => ({
        counted: null,
        toRetake: known?.toRetake ?? [],
        notUsed: [],
        missing: [],
        given: [],
        at: known?.at ?? -1,
      }));
    }
    // In one step: the photo that took the place of this one waits for the count that is asked for now.
    batch(() => {
      if (tookPages && removal.sessionId === sessionId.peek()) {
        amendAwaited({ from: changes.peek() + 1 });
        if (unlinked.peek().has(removal.id)) {
          judgedFrom.value = changes.peek() + 1;
        }
      }
      dropRemoval(removal.id);
      planRetry();
      if (tookPages) {
        tell(removal.sessionId);
      }
    });
  }

  function sendRemovals(): void {
    for (const removal of removals.peek()) {
      if (removal.accountId === ports.sender.peek() && !underWay.peek().has(removal.id)) {
        void sendRemoval(removal);
      }
    }
  }

  /**
   * Record that the core server is to remove a photo. One write turns its record into a removal, so a reload
   * neither brings the photo back nor leaves its pages on the core server.
   */
  function recordRemoval({ id, sessionId: session, accountId }: RecordedPhoto): void {
    const removal: RecordedPhoto = { id, sessionId: session, accountId };
    removals.value = [...removals.peek().filter((other) => other.id !== id), removal];
    void ports.store.put({ kind: "removal", ...removal });
  }

  /** Have a photo that goes forgotten: by the store, and by the core server where it may have it. */
  function forget(photo: Taken): void {
    // A photo that was never scaled was never sent or stored.
    if (photo.scaled === null) {
      return;
    }
    if (mayBeHeld(photo.outcome)) {
      // Before the removal is recorded: what reads the removals reads this too.
      if (photo.outcome.kind === "refused") {
        pageless.value = new Set([...pageless.peek(), photo.id]);
      }
      recordRemoval(photo);
    } else {
      void ports.store.delete(photo.id);
    }
  }

  /** The photos once a turn that the app made of one of them is given up: that one is not turned another time. */
  function withTurnTried(photos: readonly Taken[], { replaces }: Taken): readonly Taken[] {
    return photos.map((photo) => {
      if (photo.id !== replaces) {
        return photo;
      }
      const tried: Taken = { ...photo, turning: "tried" };
      keep(tried);
      return tried;
    });
  }

  /** The photos once these are gone. The caller has them forgotten afterwards. */
  function without(gone: readonly Taken[]): readonly Taken[] {
    const ids = new Set(gone.map(({ id }) => id));
    return gone.reduce<readonly Taken[]>(
      (left, photo) => passedOn(photo.turning === "app" ? withTurnTried(left, photo) : left, photo),
      taken.peek().filter((other) => !ids.has(other.id)),
    );
  }

  /** Give up a photo that the app turned and that does not prove itself. The first one shows again. */
  function dropTurned(photo: Taken): void {
    // Stored first: a reload in between sends the turned photo again and turns none anew.
    const others = without([photo]);
    const isRead = photo.outcome.kind === "read";
    if (isRead) {
      recordRemoval(photo);
    } else {
      void ports.store.delete(photo.id);
    }
    show(others);
    if (isRead) {
      sendRemovals();
    }
  }

  /**
   * The other photos that were to replace the photo that this one has replaced, as they are now. A turned photo
   * stands for the photo that it was made from, so they are to replace it. A turn of a photo that went is given up.
   */
  function rivalsSettled(photos: readonly Taken[], photo: Taken): readonly Taken[] {
    return photos.flatMap((other) => {
      if (other.id === photo.id || photo.replaces === null || other.replaces !== photo.replaces) {
        return [other];
      }
      if (photo.turning === "app") {
        const handed: Taken = { ...other, replaces: photo.id };
        keep(handed);
        return [handed];
      }
      if (other.turning === "app") {
        forget(other);
        return [];
      }
      return [other];
    });
  }

  /** Keep a photo that was read, and have the one that it replaces removed. */
  function keepRead(photo: Taken): void {
    const replaced = photo.replaces;
    if (replaced !== null) {
      // Before the answer is told: nothing may seem to wait while the replaced photo is still on the core server.
      recordRemoval({ ...photo, id: replaced });
    }
    const adopted: Taken = { ...photo, replaces: null };
    // Stored first: the change can delete the record of a photo that shows nowhere.
    keep(adopted);
    const others = rivalsSettled(taken.peek(), photo).filter((other) => other.id !== replaced);
    show(others.map((other) => (other.id === adopted.id ? adopted : other)));
    sendRemovals();
  }

  /** Keep the answer to a photo that is not read. */
  function keepUnread(photo: Taken): void {
    // A refused one that still shows beside the one that it was to replace has a thumbnail of its own.
    const isRefused = isRefusedForGood(photo.outcome);
    const answered = { ...photo, thumbnailId: isRefused && photo.replaces !== null ? photo.id : photo.thumbnailId };
    keep(answered);
    const all = taken.peek().map((other) => (other.id === photo.id ? answered : other));
    show(isRefused ? passedOn(all, answered) : all);
  }

  async function send(photo: Taken, scaled: Photo): Promise<void> {
    begin(photo.id);
    const outcome = await read(photo, scaled);
    end(photo.id);
    const current = find(photo.id);
    if (current === undefined) {
      // Removed while it was read. The core server is told after the answer, or after the lack of one, unless the
      // answer says that it holds nothing of the photo.
      if (mayBeHeld(outcome)) {
        if (outcome.kind === "refused") {
          pageless.value = new Set([...pageless.peek(), photo.id]);
        }
        sendRemovals();
      } else {
        dropRemoval(photo.id);
      }
      planRetry();
      return;
    }
    const answered: Taken = { ...current, outcome };
    const isTurnFailed =
      current.turning === "app" &&
      (outcome.kind === "read" ? !isReadUpright(outcome.pages) : isRefusedForGood(outcome));
    if (isTurnFailed) {
      dropTurned(answered);
      planRetry();
      return;
    }
    // The core server answers a repeated photo that was removed, as another tab can, with no page.
    if (outcome.kind === "read" && outcome.pages.length === 0) {
      void ports.store.delete(photo.id);
      show(without([current]));
      planRetry();
      tell(photo.sessionId);
      return;
    }
    if (outcome.kind === "read") {
      // In one step, so that the photo shows as being read until the marks are there, and the mark that its retake
      // answers does not come back in between.
      batch(() => {
        awaitMarks(answered);
        keepRead(answered);
        planRetry();
        forgetAnswered(photo);
        tell(photo.sessionId);
      });
    } else {
      keepUnread(answered);
      planRetry();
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

  /** A photo that cannot be made small: the reader is told, and what it was to replace shows again. */
  function refuse(photo: Taken): void {
    if (photo.turning === "app") {
      dropTurned(photo);
      return;
    }
    const { id, supersedes, replaces } = photo;
    if (taken.peek().some((other) => other.supersedes === id)) {
      // The reader selected another part since: that one takes the place of what this one was to go before.
      const others = taken.peek().filter((other) => other.id !== id);
      show(others.map((other) => (other.supersedes === id ? { ...other, supersedes, replaces } : other)));
      return;
    }
    const base = supersedes === null ? undefined : find(supersedes);
    const isBase = base !== undefined && !isRefusedForGood(base.outcome);
    const refused: Taken = {
      ...photo,
      outcome: { kind: "refused", code: "page_photo_malformed" },
      // What a part that the reader selects in place of this one is to replace: the photo that shows beside it.
      replaces: isBase ? base.id : replaces,
      supersedes: null,
      thumbnailId: replaces === null && supersedes === null ? photo.thumbnailId : id,
    };
    change(id, refused);
  }

  // A photo is scaled once, when it is taken, so that what waits on the device is small.
  async function prepare(photo: Taken): Promise<void> {
    // One that was removed while it waited for its turn.
    if (find(photo.id) === undefined) {
      return;
    }
    const scaled = await (photo.part === null
      ? ports.photos.scale(photo.image)
      : ports.photos.scale(imageOf(photo.part.whole), { quarters: photo.part.quarters, region: photo.part.region }));
    const current = find(photo.id);
    if (current === undefined) {
      return;
    }
    if (scaled === null) {
      refuse(current);
      return;
    }
    const { replaces, gone } = placeOf(current, taken.peek());
    const ready: Taken = { ...current, scaled, image: imageOf(scaled), replaces, supersedes: null };
    const others = without(gone).map((other) => (other.id === ready.id ? ready : other));
    // Stored before the change, which can delete the record of a photo that this one replaces.
    keep(ready);
    gone.forEach(forget);
    show(handedOn(others, ready));
    if (gone.length > 0) {
      sendRemovals();
    }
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
    const needed = neededBy(taken.value);
    const left = taken.value.filter(
      (photo) =>
        photo.accountId === account &&
        photo.sessionId !== current &&
        !aside.has(photo.sessionId) &&
        !needed.has(photo.id) &&
        isAnswered(photo.outcome),
    );
    if (left.length > 0) {
      show(taken.peek().filter((photo) => !left.includes(photo)));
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
        stored.push(takenOf(record));
      }
    }
    // Unlinked first, so that no photo shows as judged in between.
    unlinked.value = new Set([...unlinked.peek(), ...removed.map(({ id }) => id)]);
    removals.value = [...removed, ...removals.peek()];
    show(inThumbnails([...stored, ...taken.peek()].sort(byMoment)));
    const storedIds = new Set(stored.map(({ id }) => id));
    fromStore.value = new Set(taken.peek().flatMap((photo) => (storedIds.has(photo.id) ? [photo.thumbnailId] : [])));
    restored.value = true;
    deliver();
  }

  void ports.store.all().then(restore);

  /**
   * Add a photo that was taken, in place of the original if there is one. A refused photo is no original for the
   * core server, which read nothing from it.
   */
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
    const id = ports.newId();
    const photo: Taken = {
      id,
      sessionId: session,
      accountId,
      takenAt,
      image,
      scaled: null,
      outcome: SENDING,
      retakeOf: original === undefined || isRefusedForGood(original.outcome) ? null : original.id,
      isFine: false,
      isAsked: original !== undefined,
      part: null,
      replaces: null,
      supersedes: null,
      turning: null,
      thumbnailId: id,
    };
    show([...taken.peek(), photo]);
    void prepareInTurn(photo);
  }

  // Counts how often the reader chose or ended a retake, so that a late answer of the camera undoes no choice.
  let choices = 0;

  function chooseRetake(thumbnailId: string | null): void {
    choices += 1;
    retakingId.value = thumbnailId;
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
        // The new photo stands for a refused one. It goes after the new one is there, so the count never drops.
        const refused = original === undefined ? undefined : find(original.id);
        if (refused !== undefined && isRefusedForGood(refused.outcome)) {
          dropOnDevice(refused);
        }
      } else if (mine === choices) {
        retakingId.value = original?.thumbnailId ?? null;
        wanted.value = asked;
      }
    };
  }

  /** Take a photo from the list with each one that it hides, and have the core server remove its pages. */
  function drop(photo: Taken): void {
    const gone = goneWith(taken.peek(), photo);
    const others = without(gone);
    // The removals first, so that nothing seems to wait for a moment.
    gone.forEach(forget);
    show(others);
    sendRemovals();
  }

  /**
   * Take a photo from the list and the store without a removal: what the core server keeps of it stays for its
   * retention period. The reader removed nothing.
   */
  function dropOnDevice(photo: Taken): void {
    const gone = goneWith(taken.peek(), photo);
    const others = without(gone);
    // Deleted first: the change asks the store which reading sessions still wait.
    for (const { id } of gone) {
      void ports.store.delete(id);
    }
    show(others);
  }

  /** The photo that shows in this thumbnail. */
  function atThumbnail(thumbnailId: string): PagePhoto | undefined {
    return photos.peek().find((photo) => photo.thumbnailId === thumbnailId);
  }

  function sourceOf(id: string): Source | null {
    const photo = find(id);
    const whole = photo?.part?.whole ?? photo?.scaled;
    if (photo === undefined || whole === undefined || whole === null) {
      return null;
    }
    return {
      thumbnailId: photo.thumbnailId,
      whole,
      part: { quarters: photo.part?.quarters ?? 0, region: photo.part?.region ?? WHOLE },
      proposed: photos.peek().find((view) => view.id === id)?.turn ?? null,
    };
  }

  function replace(thumbnailId: string, part: PhotoPart, isTurned: boolean): void {
    const view = atThumbnail(thumbnailId);
    const base = view === undefined ? undefined : find(view.id);
    if (base === undefined) {
      return;
    }
    // Only the reader, or a turn that the app tried already, keeps the app from turning the new one.
    const turning = isTurned || base.turning === "reader" ? "reader" : base.turning === "tried" ? "tried" : null;
    const made = replacementOf(base, ports.newId(), part, turning);
    if (made === null) {
      return;
    }
    show(insertedAfter(taken.peek(), base.id, made));
    void prepareInTurn(made);
  }

  const selecting = createSelecting({
    photos: ports.photos,
    sourceOf,
    thumbnails: computed(() => new Set(photos.value.map((photo) => photo.thumbnailId))),
    replace,
    close: () => {
      openedId.value = null;
    },
  });

  /** Close what the reader looks at. */
  function close(): void {
    selecting.end();
    openedId.value = null;
  }

  const gaps = computed(() => strip.value.flatMap((item) => (item.kind === "gap" ? [item.gap] : [])));

  const unread = computed(() => {
    const account = ports.account.value;
    return taken.value.some((photo) => photo.accountId === account && canDeliver(photo.outcome));
  });

  function discard(session: string): void {
    const isDiscarded = (photo: RecordedPhoto): boolean => photo.sessionId === session;
    const discarded = [...taken.peek(), ...removals.peek()].filter(isDiscarded);
    show(taken.peek().filter((photo) => !isDiscarded(photo)));
    removals.value = removals.peek().filter((removal) => !isDiscarded(removal));
    for (const { id } of discarded) {
      void ports.store.delete(id);
    }
  }

  async function storedSessions(): Promise<readonly string[]> {
    const records = parseStoredPhotos(await ports.store.all());
    const kept = records.filter((stored) => stored.kind === "photo");
    // A photo that another page of the browser has yet to turn waits too. Of the photos that this page holds,
    // each turn that it makes is among them and waits for its answer.
    const isDone = (stored: StoredPhoto): boolean =>
      stored.kind === "photo" &&
      isAnswered(stored.outcome) &&
      (turningMode !== "itself" || find(stored.id) !== undefined || turnDue(stored, kept) === null);
    return records.flatMap((stored) => (isDone(stored) ? [] : [stored.sessionId]));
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
    storedSessions,
    discard,
    wake,
    photos,
    changes,
    words: computed(() => serverCount.value?.words ?? wordsOf(countedPages(ofSession.value))),
    pages,
    counted,
    settled,
    lastPage,
    fromStore,
    sending: computed(() => ofSession.value.some((photo) => photo.outcome.kind === "sending")),
    waiting: computed(() => {
      const account = ports.account.value;
      return (
        unread.value ||
        removals.value.some((removal) => removal.accountId === account && !underWay.value.has(removal.id))
      );
    }),
    leaveLabel: computed(() => (counted.value ? "scanDoneAction" : "skipScanAction")),
    opened: computed(() => photos.value.find((photo) => photo.thumbnailId === openedId.value) ?? null),
    selecting,
    open: (id) => {
      chooseRetake(null);
      selecting.end();
      openedId.value = thumbnailOf(id);
    },
    close,
    retakeNotice,
    missingNotice,
    cameraNote,
    missingToAccept,
    strip,
    openedGap: computed(() => gaps.value.find((gap) => gap.id === openedId.value) ?? null),
    viewfinderNote,
    takeMissing: (gapId) => {
      const gap = gaps.peek().find(({ id }) => id === gapId);
      close();
      chooseRetake(null);
      wanted.value = gap?.place ?? null;
    },
    retaking,
    retake: (id) => {
      close();
      chooseRetake(thumbnailOf(id));
    },
    stopRetaking: () => {
      chooseRetake(null);
    },
    accept: (id) => {
      const photo = find(id);
      close();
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
      close();
      drop(photo);
    },
    markAsked: (thumbnailId) => {
      const view = atThumbnail(thumbnailId);
      const photo = view === undefined ? undefined : find(view.id);
      if (photo !== undefined) {
        keep({ ...photo, isAsked: true });
        change(photo.id, { isAsked: true });
      }
    },
    recount: () => {
      const session = sessionId.peek();
      if (session !== null) {
        ask(session);
      }
    },
  };
}
