// A photo of pages as the reader is told of it: what was read, what is better
// taken again and what has to be turned.
import type { MessageKey, PlainSentence, Sentence } from "../messages";
import { rejectionMessage } from "./message-keys";
import { orientationOf, quartersToUpright } from "./orientation";
import { isWholeRegion } from "./photo-part";
import type { PhotoPage, PhotoToRetake, Quarters, RejectionCode, ScannedPage } from "./ports";
import { canDeliver, type Taken } from "./taken";

export interface PagePhoto {
  /** The identifier under which the core server records the photo. */
  readonly id: string;
  /** The identifier of its thumbnail, which a photo that replaces it takes over. */
  readonly thumbnailId: string;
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
  /** Whether taking it again helps: it is marked, or no page of it could be read and no other photo shows them. */
  readonly needsRetake: boolean;
  /** Whether the camera may still ask for it while reading (SCAN-060). */
  readonly mayAsk: boolean;
  /** The quarters clockwise that are proposed to the reader where it does not stand upright, else null. */
  readonly turn: Quarters | null;
  /** The picture as it is sent, or null until it is scaled and where the browser cannot read it. */
  readonly image: Blob | null;
}

/** What the core server says of the photos, as far as it can be told. */
export interface Judged {
  /** The pages that it takes from each photo, by the identifier of the photo. */
  readonly given: ReadonlyMap<string, readonly PhotoPage[]>;
  readonly notUsed: ReadonlySet<string>;
  /** The reason for each photo that is better taken again. */
  readonly marks: ReadonlyMap<string, PhotoToRetake["reason"]>;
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

/** The mark of a region: the reader chose where it ends, so nothing is cut off (SCAN-054). */
function withMarkOfRegion(
  photo: PagePhoto,
  pages: readonly SeenPage[],
  reason: PhotoToRetake["reason"] | undefined,
): PagePhoto {
  const whole = pages.map((page) => (page.reason === "cut_off" ? { ...page, reason: undefined } : page));
  const isUnreadable = whole.some((page) => page.reason === "unreadable");
  return withMark(photo, whole, reason === "cut_off" ? (isUnreadable ? "unreadable" : undefined) : reason);
}

/** A photo that was read, of which no page counts. */
function asNotUsed(photo: PagePhoto): PagePhoto {
  return { ...photo, tag: "unusedTag", message: "photoNotUsed", notes: [] };
}

function shown(taken: Taken, index: number, pages: readonly SeenPage[]): PagePhoto {
  const { id, thumbnailId, image, scaled, outcome } = taken;
  const unread = {
    id,
    thumbnailId,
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
    needsRetake: false,
    mayAsk: false,
    turn: null,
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

/** The refusals that another photo of the same pages helps. */
const HELPED_BY_ANOTHER_PHOTO: ReadonlySet<RejectionCode> = new Set(["page_not_recognised", "page_photo_malformed"]);

/** Whether the camera can ask for this photo. A refused region whose first photo still shows lost no page. */
function askingFor({ outcome, replaces, isAsked }: Taken, view: PagePhoto): PagePhoto {
  const isLost = outcome.kind === "refused" && HELPED_BY_ANOTHER_PHOTO.has(outcome.code) && replaces === null;
  const needsRetake = view.mark !== null || isLost;
  return { ...view, needsRetake, mayAsk: needsRetake && !isAsked };
}

/**
 * The highest page number that is told of the pages that are given. A photo of which nothing is told yet counts with
 * its own numbers.
 */
export function lastPageOf(
  given: ReadonlyMap<string, readonly PhotoPage[]>,
  photos: readonly Pick<Taken, "id" | "outcome">[],
): number | null {
  const told = [...given.values()].flatMap((pages) => pages.flatMap((page) => (page.given ? (page.number ?? []) : [])));
  const own = photos.flatMap(({ id, outcome }) =>
    given.has(id) || outcome.kind !== "read" ? [] : numbersOf(outcome.pages).filter((number) => number !== null),
  );
  const numbers = [...told, ...own];
  return numbers.length === 0 ? null : Math.max(...numbers);
}

/**
 * The photo at this place as the reader sees it. One that does not stand upright is marked to be turned, and what
 * looks cut off or unreadable on turned text is not told (SCAN-056).
 */
export function photoView(taken: Taken, index: number, judged: Judged): PagePhoto {
  return askingFor(taken, judgedView(taken, index, judged));
}

function judgedView(taken: Taken, index: number, { given, notUsed, marks }: Judged): PagePhoto {
  const { id, outcome, isFine, part } = taken;
  if (outcome.kind !== "read") {
    return shown(taken, index, []);
  }
  const pages = seenPages(outcome.pages, given.get(id), givenElsewhere(given, id));
  const view = shown(taken, index, pages);
  if (notUsed.has(id)) {
    return asNotUsed(view);
  }
  const orientation = isFine ? null : orientationOf(outcome.pages);
  if (orientation !== null) {
    return {
      ...view,
      tag: "turnTag",
      turn: quartersToUpright(orientation),
      notes: [...view.notes, { message: "turnPhotoNote", values: {} }],
    };
  }
  const isRegion = part !== null && !isWholeRegion(part.region);
  return (isRegion ? withMarkOfRegion : withMark)(view, pages, marks.get(id));
}
