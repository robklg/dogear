import type { JSX } from "preact";

export type IconName = "back" | "add" | "close";

// Strokes on a grid of 24, drawn with the colour of the text around them.
const strokes: Readonly<Record<IconName, JSX.Element>> = {
  back: <path d="M15 5l-7 7 7 7" />,
  add: <path d="M12 5v14M5 12h14" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
};

/** A picture beside a text that says the same, so assistive technology skips it. */
export function Icon({ name }: { readonly name: IconName }): JSX.Element {
  return (
    <svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {strokes[name]}
    </svg>
  );
}
