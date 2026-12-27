import type { Logic } from "../logic";

/** What "Read on" does at the top of a screen of a stopped reading session, or nothing where the reader cannot. */
export function readOnOf({ reading }: Logic): (() => void) | undefined {
  return reading.canReadOn.value ? reading.readOn : undefined;
}
