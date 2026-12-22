import type { JSX } from "preact";

interface CoverProps {
  /** Where the browser finds the picture, or null for a book without one. */
  readonly url: string | null;
  /** The title of the book, set on a plain cover. Without it nothing shows where the picture is missing. */
  readonly title?: string;
  /** What a person who cannot see the picture hears. Empty where the title of the book is next to it. */
  readonly description?: string;
  /** How much room the cover has: in the grid of books, or as the book that is offered. */
  readonly size?: "tile" | "large";
}

function Picture({ url, description }: { readonly url: string; readonly description: string }): JSX.Element {
  return (
    // Another address is another picture, which is not hidden because an earlier one did not load.
    <img
      key={url}
      src={url}
      alt={description}
      onError={(event) => {
        event.currentTarget.hidden = true;
      }}
    />
  );
}

/**
 * The cover of a book, with its corner folded. With a title, a plain cover
 * lies under the picture: a book without a picture, or one that does not
 * load, shows its title on paper. Without a title, a picture that does not
 * load leaves nothing behind.
 */
export function Cover({ url, title, description = "", size }: CoverProps): JSX.Element {
  return (
    <span class="cover" data-size={size}>
      {title === undefined ? null : (
        // The title is beside the cover as text, so assistive technology skips this one.
        <span class="cover-title" aria-hidden="true">
          {title}
        </span>
      )}
      {url === null ? null : <Picture url={url} description={description} />}
    </span>
  );
}
