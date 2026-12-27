import type { JSX } from "preact";

interface ChipProps {
  readonly label: string;
  /** The filter that the chip stands for is on. */
  readonly pressed: boolean;
  readonly press: () => void;
  /** The accessible name and the tooltip, where the label is a picture or an abbreviation. */
  readonly name?: string;
  /** The toggle cannot be turned now. It stays in the page and keeps the focus. */
  readonly unavailable?: boolean;
  /** The language of the label, where it is not that of the page. */
  readonly language?: string | null;
}

/** A toggle: for a filter, or for one choice of several. */
export function Chip({ label, pressed, press, name, unavailable, language }: ChipProps): JSX.Element {
  return (
    <button
      type="button"
      class="chip"
      aria-pressed={pressed}
      aria-label={name}
      title={name}
      aria-disabled={unavailable === true ? true : undefined}
      lang={language ?? undefined}
      onClick={unavailable === true ? undefined : press}
    >
      {label}
    </button>
  );
}
