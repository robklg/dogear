import type { ComponentChildren, JSX } from "preact";

/** The actions that end or remove something, at the end of a screen. The one that deletes comes last. */
export function EndActions({ children }: { readonly children: ComponentChildren }): JSX.Element {
  return <div class="end-actions">{children}</div>;
}
