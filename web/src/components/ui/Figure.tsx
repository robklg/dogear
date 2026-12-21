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
 * A number that is read from a distance. Lexend has no digits of one width,
 * so each digit gets a place of the same width, and a value that changes
 * every second does not move.
 */
export function Figure({ value, role, labelledBy }: FigureProps): JSX.Element {
  return (
    <p class="figure" role={role} aria-labelledby={labelledBy}>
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
    </p>
  );
}
