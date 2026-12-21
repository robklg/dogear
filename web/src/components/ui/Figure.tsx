import type { JSX } from "preact";

interface FigureProps {
  /** The value as a person reads it, such as a reading time. */
  readonly value: string;
  readonly role?: "timer";
  /** The id of the element that names the figure. */
  readonly labelledBy?: string;
}

function isDigit(character: string): boolean {
  return character >= "0" && character <= "9";
}

/**
 * The characters of a value, each digit in a place of the same width. Lexend
 * has no digits of one width, and a value that changes every second must not
 * move.
 */
export function Digits({ value }: { readonly value: string }): JSX.Element {
  return (
    <>
      {Array.from(value).map((character, index) =>
        // The characters are replaced as a whole, so a place identifies one.
        isDigit(character) ? (
          <span key={index} class="digit">
            {character}
          </span>
        ) : (
          character
        ),
      )}
    </>
  );
}

/** A number that is read from a distance. */
export function Figure({ value, role, labelledBy }: FigureProps): JSX.Element {
  return (
    <p class="figure" role={role} aria-labelledby={labelledBy}>
      <Digits value={value} />
    </p>
  );
}
