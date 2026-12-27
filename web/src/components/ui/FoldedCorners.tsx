import type { ComponentChildren, JSX } from "preact";

const CORNERS = 12;

interface FoldedCornersProps {
  /** The corners settle around the middle, once. */
  readonly moves: boolean;
  /** What stands in the middle of them. */
  readonly children: ComponentChildren;
}

/**
 * Twelve folded page corners, the sign of the app and of the dog-ears, around
 * what is celebrated. src/app.css places each and lets them settle.
 */
export function FoldedCorners({ moves, children }: FoldedCornersProps): JSX.Element {
  return (
    <div class="folded-corners" data-moves={moves ? "true" : undefined}>
      {Array.from({ length: CORNERS }, (_, nth) => (
        <svg key={nth} class="folded-corner" viewBox="14 3 5 5" aria-hidden="true" style={{ "--nth": String(nth) }}>
          <path d="M14 3v5h5z" />
        </svg>
      ))}
      {children}
    </div>
  );
}
