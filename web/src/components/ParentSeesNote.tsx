import type { JSX } from "preact";

import { messages } from "../messages";

/** That a parent can see how much and how well a reader reads (SCREEN-102). */
export function ParentSeesNote(): JSX.Element {
  return <p class="hint">{messages.value.parentSeesNote}</p>;
}
