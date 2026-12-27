// The reading time of a handed-in reading session: the time that counts, the
// question where the timer ran far longer, and the field to change it.
import { signal, type ReadonlySignal } from "@preact/signals";

import { MINUTE, readingTimeInWords } from "./format";
import type { RecordedReadingTime } from "./ports";
import type { Line } from "./progress";
import { timerMilliseconds, type Pause } from "./timer";

export interface TimeShown {
  readonly readingSessionId: string;
  /** The full minutes of the timer. */
  readonly timer: number;
  /** The full minutes that count, as far as the device knows. */
  readonly minutes: number;
  /** What to ask where the likely time counts, or null. */
  readonly question: {
    readonly minutes: number;
    readonly line: Line;
    readonly yes: Line;
  } | null;
}

interface Timed {
  readonly id: string;
  readonly startedAt: string;
  readonly stoppedAt: string;
  /** The pauses of a reading session of the device. */
  readonly pauses?: readonly Pause[];
  /** The full minutes of the timer, where the core server told them for a reading session with a pause. */
  readonly timerMinutes?: number;
}

/**
 * The reading time of a handed-in reading session, or null where the timer ran
 * under a minute, so there is nothing to change.
 */
export function timeShown(
  { id, timerMinutes, ...moments }: Timed,
  recorded: RecordedReadingTime | undefined,
  stated: ReadonlyMap<string, number>,
  locale: string,
): TimeShown | null {
  const timer = timerMinutes ?? Math.floor(timerMilliseconds(moments) / MINUTE);
  if (timer < 1) {
    return null;
  }
  const given = stated.get(id);
  const minutes = given ?? recorded?.minutes ?? timer;
  const words = (count: number): string => readingTimeInWords(count * MINUTE, locale) ?? "";
  const isAsked = given === undefined && recorded?.asked === true;
  const time = words(minutes);
  return {
    readingSessionId: id,
    timer,
    minutes,
    question: isAsked
      ? {
          minutes,
          line: { message: "timeRanLong", values: { timer: words(timer), time } },
          yes: { message: "timeYesAction", values: { time } },
        }
      : null,
  };
}

/** The field in which a reader types their reading time. */
export interface TimePanel {
  readonly readingSessionId: string;
  readonly value: string;
  /** The most that can be typed: the minutes of the timer. */
  readonly timer: string;
  /** Whether the reader asked to save a value that is no time from one minute to the timer. */
  readonly refused: boolean;
}

// The functions are properties, so a component can pass one on as a handler.
export interface TimeEditor {
  /** The open field, or null. */
  readonly panel: ReadonlySignal<TimePanel | null>;
  readonly open: (time: TimeShown) => void;
  readonly type: (value: string) => void;
  readonly save: () => void;
  readonly close: () => void;
  /** State one of the offered times, without the field. */
  readonly take: (readingSessionId: string, minutes: number) => void;
}

const WHOLE_NUMBER = /^\d+$/;

export function createTimeEditor(state: (readingSessionId: string, minutes: number) => void): TimeEditor {
  const panel = signal<TimePanel | null>(null);
  const close = (): void => {
    panel.value = null;
  };
  return {
    panel,
    open: ({ readingSessionId, minutes, timer }) => {
      panel.value = { readingSessionId, value: String(minutes), timer: String(timer), refused: false };
    },
    type: (value) => {
      const open = panel.peek();
      if (open !== null) {
        panel.value = { ...open, value, refused: false };
      }
    },
    save: () => {
      const open = panel.peek();
      if (open === null) {
        return;
      }
      const typed = open.value.trim();
      const minutes = Number(typed);
      if (!WHOLE_NUMBER.test(typed) || minutes < 1 || minutes > Number(open.timer)) {
        panel.value = { ...open, refused: true };
        return;
      }
      close();
      state(open.readingSessionId, minutes);
    },
    close,
    take: state,
  };
}
