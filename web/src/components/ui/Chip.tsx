import type { JSX } from "preact";

interface ChipProps {
  readonly label: string;
  /** The filter that the chip stands for is on. */
  readonly pressed: boolean;
  readonly press: () => void;
  /** The accessible name and the tooltip, where the label is a picture or an abbreviation. */
  readonly name?: string;
}

/** A toggle for a filter. */
export function Chip({ label, pressed, press, name }: ChipProps): JSX.Element {
  return (
    <button type="button" class="chip" aria-pressed={pressed} aria-label={name} title={name} onClick={press}>
      {label}
    </button>
  );
}
