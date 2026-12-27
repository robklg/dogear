// The celebration of a finished book: its cover, the statistics of that reading
// and how the goals went. The finish is on the device, so the celebration needs
// no core server; its numbers come only from a whole answer.
import { computed, signal, type ReadonlySignal, type Signal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { Books } from "./books";
import type { FinishedBooks, FoundFinishedBook } from "./finished-books";
import { averagesOfBook, countsOfBook, type GoalLine } from "./goals-of-book";
import type { Navigation } from "./navigation";
import type { ReadingSessionStatistics, Statistic } from "./ports";
import type { JustFinished, Line } from "./progress";
import { submittedShown } from "./quiz";
import type { Reading } from "./reading";
import { skills } from "./skills";
import { celebrationStatistics, statisticsOf, valueIn, type ShownStatistic } from "./statistics";
import type { StatisticsOverTime } from "./statistics-over-time";
import type { View } from "./view";

export interface ShownCelebration {
  readonly bookId: string;
  readonly title: string;
  readonly cover: string | null;
  /** It opens from the finish, so it moves once (SCREEN-091). */
  readonly isNew: boolean;
  /** What the reader read, or empty while it is not known and without a reading session. */
  readonly statistics: readonly ShownStatistic[];
  /** What to say in place of the numbers, or null. */
  readonly notice: MessageKey | null;
  /** How the goals went. Without one the part is absent. */
  readonly lines: readonly Line[];
}

export interface CelebrationFrom extends Pick<ShownCelebration, "bookId" | "title" | "cover" | "isNew"> {
  /** The finished book as the finished books hold it, or null. */
  readonly found: FoundFinishedBook | null;
  /** The book progress that the device knew before the finish, while it is still whole, or null. */
  readonly known: readonly Statistic[] | null;
  /** The finish is settled and no finished book came of it. */
  readonly isWithoutEntry: boolean;
  readonly isOffline: boolean;
  /** The statistics over time, while they are whole for the book, or null. */
  readonly sessions: readonly ReadingSessionStatistics[] | null;
  readonly goals: readonly string[];
  readonly locale: string;
}

function hasReading(statistics: readonly Statistic[]): boolean {
  return (valueIn(statistics, "reading_sessions") ?? 0) > 0;
}

/** The numbers of the reading: those of the whole finished book, else those that the device knew before the finish. */
function numbersOf({ found, known }: CelebrationFrom): readonly Statistic[] | null {
  if (found?.told === true && hasReading(found.statistics)) {
    return found.statistics;
  }
  return known !== null && hasReading(known) ? known : null;
}

/** Whether there is certainly nothing to tell: a book without a reading session, or a finish that left no book. */
function hasNothing({ found, known, isWithoutEntry }: CelebrationFrom): boolean {
  return found?.told === true || known !== null || isWithoutEntry;
}

const placeOfSkill = ({ skill }: GoalLine): number => skills.findIndex(({ value }) => value === skill);

/** How the goals went, in the order of the skills, and after them once that too little is known. */
function linesOf(from: CelebrationFrom, numbers: readonly Statistic[] | null): readonly Line[] {
  const { bookId, goals, sessions } = from;
  const counts = numbers === null ? [] : countsOfBook({ statistics: numbers, goals });
  const averages =
    sessions === null
      ? { lines: [], tooFew: false }
      : averagesOfBook({ sessions, bookId, goals, locale: from.locale });
  const lines: Line[] = [...counts, ...averages.lines]
    .sort((one, other) => placeOfSkill(one) - placeOfSkill(other))
    .map(({ message, values }) => ({ message, values }));
  return averages.tooFew ? [...lines, { message: "celebrationTooFew", values: {} }] : lines;
}

export function celebrationOf(from: CelebrationFrom): ShownCelebration {
  const { bookId, title, cover, isNew, isOffline } = from;
  const numbers = numbersOf(from);
  const isEmpty = numbers === null && hasNothing(from);
  const notice = isOffline ? "celebrationOffline" : "celebrationAwaited";
  return {
    bookId,
    title,
    cover,
    isNew,
    statistics: numbers === null ? [] : statisticsOf(numbers, celebrationStatistics, from.locale),
    notice: numbers === null && !isEmpty ? notice : null,
    lines: isEmpty ? [] : linesOf(from, numbers),
  };
}

// The functions are properties, so a component can pass one on as a handler.
export interface Celebration {
  /** Null while there is no book to celebrate. */
  readonly shown: ReadonlySignal<ShownCelebration | null>;
  /** Whether it stands over the screen of a submitted reading session, which no link leads away from. */
  readonly isOverSession: ReadonlySignal<boolean>;
  /** Open it again, for a finished book (SCREEN-090). */
  readonly open: () => void;
  /** Back to the submitted reading session it opened over, and else to the books. */
  readonly done: () => void;
}

export interface CelebrationPorts {
  readonly view: Pick<View, "screen" | "celebrated">;
  readonly reading: Pick<Reading, "session" | "pendingWrites" | "waitingCauses">;
  readonly books: Pick<Books, "titleOf" | "coverOf">;
  readonly finishedBooks: Pick<FinishedBooks, "find" | "settled" | "isUnreachable" | "look">;
  readonly justFinished: Signal<JustFinished | null>;
  readonly statisticsOverTime: Pick<StatisticsOverTime, "sessionsFor">;
  readonly behind: { readonly lacks: (bookId: string) => boolean };
  readonly goals: ReadonlySignal<readonly string[]>;
  readonly unanswered: ReadonlySignal<boolean>;
  readonly navigation: Pick<Navigation, "open" | "back" | "home">;
}

export function createCelebration(ports: CelebrationPorts): Celebration {
  const { view, reading, books, finishedBooks, justFinished, navigation } = ports;
  const isOpen = computed(() => view.screen.value === "celebration");
  const isOverSession = computed(() => isOpen.value && submittedShown(reading.session.value) !== null);
  const isOffline = computed(
    () =>
      finishedBooks.isUnreachable.value ||
      ports.unanswered.value ||
      [...reading.waitingCauses.value.values()].includes("unreachable"),
  );

  // Its numbers count up with time, so they are asked for each time it opens. Once left, it moves no more.
  const wasOpen = signal(false);
  isOpen.subscribe((open) => {
    if (open) {
      void finishedBooks.look();
    } else if (wasOpen.peek()) {
      const just = justFinished.peek();
      if (just !== null) {
        justFinished.value = { ...just, isNew: false };
      }
    }
    wasOpen.value = open;
  });

  return {
    shown: computed(() => {
      const bookId = view.celebrated.value;
      if (bookId === null) {
        return null;
      }
      const just = justFinished.value?.bookId === bookId ? justFinished.value : null;
      const known = just?.known ?? null;
      const found = finishedBooks.find(bookId);
      const isPending = reading.pendingWrites.value.some(
        (write) => write.kind === "finish" && write.bookId === bookId,
      );
      return celebrationOf({
        bookId,
        title: books.titleOf(bookId) ?? "",
        cover: books.coverOf(bookId),
        isNew: just?.isNew === true,
        found,
        known: known !== null && known.isWhole() && !ports.behind.lacks(bookId) ? known.statistics : null,
        isWithoutEntry: found === null && !isPending && finishedBooks.settled.value,
        isOffline: isOffline.value,
        sessions: ports.statisticsOverTime.sessionsFor(bookId),
        goals: ports.goals.value,
        locale: locale.value,
      });
    }),
    isOverSession,
    open: () => {
      navigation.open("celebration");
    },
    done: () => {
      if (isOverSession.peek()) {
        navigation.back();
      } else {
        navigation.home();
      }
    },
  };
}
