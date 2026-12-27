// The reading intervals of a reading session as the stand-ins hold them, by the
// rules of server/domain (reading.py) and server/derived (reading.py).
import type { ReadingInterval, ReadingSession } from "../api/generated/client.schemas";

type Ended = ReadingInterval & { readonly stoppedAt: string };

const DAY_IN_A_MOMENT = 10;

function at(moment: string): number {
  return Date.parse(moment);
}

function isEnded(interval: ReadingInterval): interval is Ended {
  return interval.stoppedAt !== undefined;
}

/** The reading intervals of a recorded reading session, in order. Only the last one can lack a stop. */
export function recordedIntervals({ startedAt, stoppedAt, intervals }: ReadingSession): readonly ReadingInterval[] {
  return intervals ?? [{ startedAt, ...(stoppedAt === undefined ? {} : { stoppedAt }) }];
}

/** The reading session with these intervals, and the state and the last stop that follow from them. */
export function withIntervals(readingSession: ReadingSession, intervals: readonly ReadingInterval[]): ReadingSession {
  const rest: ReadingSession = { ...readingSession };
  delete rest.intervals;
  delete rest.stoppedAt;
  const stoppedAt = intervals.at(-1)?.stoppedAt;
  return {
    ...rest,
    state: stoppedAt === undefined ? "reading" : "awaiting_summary",
    ...(stoppedAt === undefined ? {} : { stoppedAt }),
    ...(intervals.length > 1 ? { intervals: [...intervals] } : {}),
  };
}

function isInOrder(startedAt: string, given: readonly ReadingInterval[]): boolean {
  const [first] = given;
  if (first === undefined || at(first.startedAt) !== at(startedAt)) {
    return false;
  }
  return given.every((interval, nth) => {
    const before = given[nth - 1]?.stoppedAt;
    const isAfter = before === undefined ? nth === 0 : at(interval.startedAt) >= at(before);
    return isAfter && (interval.stoppedAt === undefined || at(interval.stoppedAt) >= at(interval.startedAt));
  });
}

/** Two that overlap are one. Two that only touch stay two. */
function unionOf(intervals: readonly Ended[]): readonly Ended[] {
  const merged: Ended[] = [];
  for (const next of [...intervals].sort((one, other) => at(one.startedAt) - at(other.startedAt))) {
    const last = merged.at(-1);
    const isSame =
      last !== undefined && at(next.startedAt) === at(last.startedAt) && at(next.stoppedAt) === at(last.stoppedAt);
    if (last !== undefined && (isSame || at(next.startedAt) < at(last.stoppedAt))) {
      const stoppedAt = at(next.stoppedAt) > at(last.stoppedAt) ? next.stoppedAt : last.stoppedAt;
      merged[merged.length - 1] = { startedAt: last.startedAt, stoppedAt };
    } else {
      merged.push(next);
    }
  }
  return merged;
}

function moments(intervals: readonly ReadingInterval[]): string {
  return JSON.stringify(
    intervals.map(({ startedAt, stoppedAt }) => [at(startedAt), stoppedAt === undefined ? null : at(stoppedAt)]),
  );
}

/** The union of what is recorded and what a device sends (SES-017), or the refusal of the list. */
export function recordTimer(
  readingSession: ReadingSession,
  given: readonly ReadingInterval[],
): ReadingSession | "reading_session_completed" | "reading_intervals_out_of_order" {
  if (readingSession.state === "completed") {
    return "reading_session_completed";
  }
  if (!isInOrder(readingSession.startedAt, given)) {
    return "reading_intervals_out_of_order";
  }
  const recorded = recordedIntervals(readingSession);
  // The first start is that of the reading session, as it is recorded, and that of a running interval is too:
  // the string holds its day (SES-015).
  const runningSince = recorded.find((interval) => !isEnded(interval))?.startedAt;
  const sent = given.map((interval, nth) => {
    if (nth === 0) {
      return { ...interval, startedAt: readingSession.startedAt };
    }
    return runningSince !== undefined && at(interval.startedAt) === at(runningSince)
      ? { ...interval, startedAt: runningSince }
      : interval;
  });
  const ended = unionOf([...recorded.filter(isEnded), ...sent.filter(isEnded)]);
  const lastStop = ended.at(-1)?.stoppedAt;
  // A running start before the last stop, or of an interval that ended, is from an older list.
  const [running] = [...recorded, ...sent]
    .filter((interval) => !isEnded(interval))
    .filter(
      ({ startedAt }) =>
        lastStop === undefined ||
        (at(startedAt) >= at(lastStop) && ended.every((other) => at(other.startedAt) !== at(startedAt))),
    )
    .sort((one, other) => at(one.startedAt) - at(other.startedAt));
  const next = running === undefined ? ended : [...ended, running];
  return moments(next) === moments(recorded) ? readingSession : withIntervals(readingSession, next);
}

/** The reading session without its running interval, where one before it ended (SES-018). */
export function endedTimer(readingSession: ReadingSession): ReadingSession {
  const intervals = recordedIntervals(readingSession);
  return readingSession.state === "reading" && intervals.length > 1
    ? withIntervals(readingSession, intervals.slice(0, -1))
    : readingSession;
}

/** The time of the timer: the sum of the intervals that ended (SES-005). */
export function timerMilliseconds(readingSession: ReadingSession): number {
  return recordedIntervals(readingSession)
    .filter(isEnded)
    .reduce((sum, { startedAt, stoppedAt }) => sum + at(stoppedAt) - at(startedAt), 0);
}

/** A part of a reading time on the day of one interval. */
export interface DayTime {
  /** Missing for the first interval of a reading session that was recorded without a day. */
  readonly day: string | undefined;
  /** When the first interval of the day started. */
  readonly startedAt: string;
  readonly milliseconds: number;
}

/**
 * The part of a reading time on the day of each interval that ended, the earliest day first. A time that is
 * shorter than the timer is taken from the longest intervals first (SES-019).
 */
export function timeOfDays(
  readingSession: ReadingSession,
  firstDay: string | undefined,
  readingTime: number,
): readonly DayTime[] {
  const lengths = recordedIntervals(readingSession)
    .map((interval, nth) => ({
      nth,
      startedAt: interval.startedAt,
      day: nth === 0 ? firstDay : interval.startedAt.slice(0, DAY_IN_A_MOMENT),
      length: isEnded(interval) ? at(interval.stoppedAt) - at(interval.startedAt) : null,
    }))
    .flatMap(({ length, ...rest }) => (length === null ? [] : [{ ...rest, length }]))
    .sort((one, other) => one.length - other.length);
  let left = readingTime;
  const parts = lengths.map((interval, place) => {
    const milliseconds = Math.min(interval.length, Math.floor(left / (lengths.length - place)));
    left -= milliseconds;
    return { ...interval, milliseconds };
  });
  const days = new Map<string | undefined, DayTime>();
  for (const { day, startedAt, milliseconds } of parts.sort((one, other) => one.nth - other.nth)) {
    const before = days.get(day);
    days.set(day, {
      day,
      startedAt: before?.startedAt ?? startedAt,
      milliseconds: (before?.milliseconds ?? 0) + milliseconds,
    });
  }
  return [...days.values()];
}
