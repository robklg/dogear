import type { JSX } from "preact";

interface ChipProps {
  readonly label: string;
  /** The filter that the chip stands for is on. */
  readonly pressed: boolean;
  readonly press: () => void;
}

/** A toggle for a filter. */
export function Chip({ label, pressed, press }: ChipProps): JSX.Element {
  return (
    <button type="button" class="chip" aria-pressed={pressed} onClick={press}>
      {label}
    </button>
  );
}
