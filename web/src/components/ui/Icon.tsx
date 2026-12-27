import type { JSX } from "preact";

export type IconName = "back" | "add" | "close" | "again" | "graph" | "words";

// Strokes on a grid of 24, drawn with the colour of the text around them.
const strokes: Readonly<Record<IconName, JSX.Element>> = {
  back: <path d="M15 5l-7 7 7 7" />,
  add: <path d="M12 5v14M5 12h14" />,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  again: <path d="M19 12a7 7 0 1 1-2-5M17.5 3v4.5H13" />,
  graph: <path d="M4 15l5-6 4 3 7-7M4 20h16" />,
  // An open book.
  words: <path d="M12 6.5C10 5 7 4.5 4 5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5zm0 0v13" />,
};

/** A picture beside a text that says the same, so assistive technology skips it. */
export function Icon({ name }: { readonly name: IconName }): JSX.Element {
  return (
    <svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {strokes[name]}
    </svg>
  );
}
