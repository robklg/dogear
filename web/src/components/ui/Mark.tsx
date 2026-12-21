import type { JSX } from "preact";

/** The mark of the app: a page with a folded corner. The name of the app is next to it. */
export function Mark(): JSX.Element {
  return (
    <svg class="mark" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 3h9l5 5v13H5z" />
      <path class="fold" d="M14 3v5h5z" />
    </svg>
  );
}
