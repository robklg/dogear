import type { JSX } from "preact";

import type { SpineShown } from "../../logic";
import { movesAs } from "./movesAs";
import { Ribbon } from "./Ribbon";

interface SpineProps {
  readonly title: string;
  readonly look: SpineShown;
  /** The book, which moves by this name to the place of the current book. */
  readonly bookId?: string;
  /** The book that was current until the reader chose another: it moves before the shelf. */
  readonly left?: boolean;
  /** The book has an unfinished reading session: the spine carries the ribbon, which moves with it. */
  readonly marked?: boolean;
}

/** The narrow side of a book on a shelf. The name of the button around it says the title. */
export function Spine({ title, look, bookId, left, marked }: SpineProps): JSX.Element {
  const { thickness, background, ink } = look;
  return (
    <span
      class="book-spine"
      aria-hidden="true"
      // While the colour of its cover is awaited, a spine is plain like an empty cover.
      data-ink={background === null ? undefined : ink}
      data-left={left}
      style={{
        "--thickness": String(thickness),
        ...(background === null ? {} : { "--spine-colour": background }),
        ...movesAs(bookId),
      }}
    >
      <span class="spine-title">{title}</span>
      <Ribbon shown={marked} />
    </span>
  );
}
