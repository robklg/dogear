import type { JSX } from "preact";

interface CoverProps {
  /** Where the browser finds the picture. */
  readonly url: string;
  /** What a person who cannot see the picture hears. Empty where the title of the book is next to it. */
  readonly description?: string;
}

/** The cover of a book, with its corner folded. A picture that does not load leaves nothing behind. */
export function Cover({ url, description = "" }: CoverProps): JSX.Element {
  return (
    <span class="cover">
      {/* Another address is another picture, which is not hidden because an earlier one did not load. */}
      <img
        key={url}
        src={url}
        alt={description}
        onError={(event) => {
          event.currentTarget.hidden = true;
        }}
      />
    </span>
  );
}
