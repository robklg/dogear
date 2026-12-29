// The books of the chosen reader, as a parent sees them: each with where the reader is, the statistics of the latest
// reading and its figures beside the usual ones (SCREEN-104). One read serves the list and the screen of one book, so a
// move between them asks nothing. The device keeps nothing of it.
import { computed, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { BookOfReader, Covers, HouseholdReadingApi } from "./ports";
import type { Line } from "./progress";
import { createReaderRead, placeOfBook, type ReaderReadPorts } from "./reader-overview";
import { bookFigures, bookStatistics, statisticsOf, type ShownStatistic } from "./statistics";

/** One figure of a book beside the usual one. A value that is missing is null, and shows as a dash. */
export interface ShownFigure {
  readonly key: string;
  readonly name: MessageKey;
  readonly book: string | null;
  readonly usual: string | null;
}

export interface ShownReaderBook {
  readonly id: string;
  readonly title: string;
  readonly author: string | null;
  /** Where the browser finds the cover, or null where the book has none. */
  readonly cover: string | null;
  /** The page of the bookmark or that the book is finished, or null. */
  readonly place: Line | null;
  /** Whether a reading session in it is handed in. */
  readonly read: boolean;
  readonly statistics: readonly ShownStatistic[];
  /** The figures that the book or the usual ones have. */
  readonly figures: readonly ShownFigure[];
  /** Whether one of the figures shows a dash. */
  readonly missing: boolean;
}

/** The books that the core server told of a reader. */
export interface KnownBooks {
  readonly readerId: string;
  readonly bookIds: readonly string[];
}

// The functions are properties, so a component can pass one on as a handler.
export interface ReaderBooks {
  /** Null while there is no answer. */
  readonly shown: ReadonlySignal<readonly ShownReaderBook[] | null>;
  /** The chosen book among them, or null. */
  readonly book: ReadonlySignal<ShownReaderBook | null>;
  /** That the reader has no book, or null. */
  readonly none: ReadonlySignal<Line | null>;
  /** What "usually" means, where a figure shows on the screen of the books, or null. */
  readonly hint: ReadonlySignal<Line | null>;
  /** The same for the screen of the chosen book. */
  readonly bookHint: ReadonlySignal<Line | null>;
  /** What to say in their place, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly choose: (bookId: string) => void;
  readonly wake: () => Promise<void>;
}

export interface ReaderBooksPorts extends ReaderReadPorts {
  readonly api: Pick<HouseholdReadingApi, "listBooksOfReader">;
  readonly covers: Pick<Covers, "ofBook">;
  /** The name of the chosen reader, or null while none is known. */
  readonly name: ReadonlySignal<string | null>;
  /** The chosen book of the chosen reader, or null. */
  readonly chosenBookId: ReadonlySignal<string | null>;
  readonly onChosen: (readerId: string, bookId: string) => void;
  /** Called with the books of each answer. */
  readonly onKnown: (books: KnownBooks) => void;
}

interface Answered {
  readonly readerId: string;
  readonly books: readonly BookOfReader[];
}

function figuresOf({ figures, usualFigures }: BookOfReader, shownIn: string): readonly ShownFigure[] {
  const own = statisticsOf(figures, bookFigures, shownIn);
  const usual = statisticsOf(usualFigures, bookFigures, shownIn);
  return bookFigures.flatMap((key) => {
    const of = own.find((figure) => figure.key === key);
    const beside = usual.find((figure) => figure.key === key);
    const name = (of ?? beside)?.name;
    return name === undefined ? [] : [{ key, name, book: of?.value ?? null, usual: beside?.value ?? null }];
  });
}

/** A book of a reader as it shows. */
export function shownReaderBook(
  told: BookOfReader,
  shownIn: string,
  coverOf: (bookId: string) => string,
): ShownReaderBook {
  const { book, lastPage, finishedAt, statistics } = told;
  const read = statistics.length > 0;
  const figures = read ? figuresOf(told, shownIn) : [];
  return {
    id: book.id,
    title: book.title,
    author: book.author ?? null,
    cover: book.hasCover ? coverOf(book.id) : null,
    place: placeOfBook(book, lastPage, finishedAt !== undefined),
    read,
    statistics: statisticsOf(statistics, bookStatistics, shownIn),
    figures,
    missing: figures.some((figure) => figure.book === null || figure.usual === null),
  };
}

export function createReaderBooks(ports: ReaderBooksPorts): ReaderBooks {
  const read = createReaderRead<Answered>(ports, async (readerId) => {
    const answer = await ports.api.listBooksOfReader(readerId);
    return answer.kind === "confirmed" ? { kind: "confirmed", data: { readerId, books: answer.data } } : answer;
  });
  read.value.subscribe((answered) => {
    if (answered !== null) {
      ports.onKnown({ readerId: answered.readerId, bookIds: answered.books.map(({ book }) => book.id) });
    }
  });

  const shown = computed(() => {
    const answered = read.value.value;
    const shownIn = locale.value;
    return answered === null ? null : answered.books.map((told) => shownReaderBook(told, shownIn, ports.covers.ofBook));
  });
  const book = computed(() => shown.value?.find(({ id }) => id === ports.chosenBookId.value) ?? null);

  function aboutReader(message: MessageKey, holds: boolean): Line | null {
    const name = ports.name.value;
    return holds && name !== null ? { message, values: { reader: name } } : null;
  }

  return {
    shown,
    book,
    none: computed(() => aboutReader("readerBooksNone", shown.value?.length === 0)),
    hint: computed(() =>
      aboutReader("readerFiguresHint", shown.value?.some(({ figures }) => figures.length > 0) === true),
    ),
    bookHint: computed(() => aboutReader("readerFiguresHint", (book.value?.figures.length ?? 0) > 0)),
    notice: computed(() => (shown.value === null ? read.pending.value : null)),
    choose: (bookId) => {
      const readerId = ports.readerId.peek();
      if (readerId !== null) {
        ports.onChosen(readerId, bookId);
      }
    },
    wake: read.wake,
  };
}
