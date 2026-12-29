import type { JSX } from "preact";

/** Over the thumbnail of a photo that has no answer yet: a veil, a ring and a word. */
export function BeingRead({ label }: { readonly label: string }): JSX.Element {
  return (
    <span class="being-read">
      <span class="spinner" />
      <span>{label}</span>
    </span>
  );
}
