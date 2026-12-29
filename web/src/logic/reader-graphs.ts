// The graphs of the chosen reader, as a parent sees them: those of the statistics screen, in words about the reader
// (SCREEN-101). They are asked for only while their screen shows, and the device keeps nothing of them.
import { computed, signal, type ReadonlySignal } from "@preact/signals";

import { locale, type MessageKey } from "../messages";
import type { AverageChoice } from "./average-choice";
import type { LanguageCode } from "./languages";
import type { DayRead, HouseholdReadingApi, ReaderStatistics } from "./ports";
import { createReaderRead, type ReaderReadPorts } from "./reader-overview";
import { shownOverTime, type ShownOverTime } from "./statistics-over-time";
import { wordingAbout } from "./wording";

// The functions are properties, so a component can pass one on as a handler.
export interface ReaderGraphs {
  /** Null while no reading of the last 52 weeks is known. */
  readonly shown: ReadonlySignal<ShownOverTime | null>;
  /** What to say in its place, or null. */
  readonly notice: ReadonlySignal<MessageKey | null>;
  readonly chooseLanguage: (language: LanguageCode) => void;
  readonly chooseAverage: (count: string) => void;
  /** Ask once more: when the network returns or the app comes to the foreground. */
  readonly wake: () => Promise<void>;
}

export interface ReaderGraphsPorts extends ReaderReadPorts {
  readonly api: Pick<HouseholdReadingApi, "getReadingOfReader" | "getStatisticsOfReader">;
  /** The name of the chosen reader, or null while none is known. */
  readonly name: ReadonlySignal<string | null>;
  /** The choice of the account that looks. */
  readonly average: AverageChoice;
}

interface Answered extends ReaderStatistics {
  /** The days read, those of unfinished reading sessions included. */
  readonly days: readonly DayRead[];
}

export function createReaderGraphs(ports: ReaderGraphsPorts): ReaderGraphs {
  const { api, average } = ports;
  const read = createReaderRead<Answered>(ports, async (readerId) => {
    // Both together, so the graphs and the weeks are of the same moment.
    const [statistics, reading] = await Promise.all([
      api.getStatisticsOfReader(readerId),
      api.getReadingOfReader(readerId),
    ]);
    if (statistics.kind !== "confirmed") {
      return statistics;
    }
    return reading.kind === "confirmed"
      ? { kind: "confirmed", data: { ...statistics.data, days: reading.data.days } }
      : reading;
  });

  // The chosen book language is of one reader.
  const language = signal<LanguageCode | null>(null);
  ports.readerId.subscribe(() => {
    language.value = null;
  });

  const shown = computed(() => {
    const answered = read.value.value;
    const name = ports.name.value;
    if (answered === null || name === null) {
      return null;
    }
    return shownOverTime({
      sessions: answered.sessions,
      days: answered.days,
      // Without goals the weeks stand first and every graph after them.
      goals: [],
      language: language.value,
      count: average.count.value,
      today: read.today.value,
      locale: locale.value,
      titleOf: (bookId) => answered.titles.get(bookId) ?? null,
      wording: wordingAbout(name),
    });
  });

  return {
    shown,
    notice: computed(() => {
      if (shown.value !== null) {
        return null;
      }
      return read.value.value !== null ? "readerGraphsEmpty" : read.pending.value;
    }),
    chooseLanguage: (chosen) => {
      language.value = chosen;
    },
    chooseAverage: average.choose,
    wake: read.wake,
  };
}
