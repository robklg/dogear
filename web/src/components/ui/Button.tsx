import type { ComponentChildren, JSX } from "preact";

interface ButtonProps {
  /** What the button says. */
  readonly children: ComponentChildren;
  /**
   * An outline, unless the button is the primary action of the screen, reads as text, is a cover or a spine, or is
   * round and holds an icon.
   */
  readonly variant?: "primary" | "quiet" | "text" | "tile" | "spine" | "icon";
  /** What a press does. A button that sends its form leaves it to the form. */
  readonly press?: (() => void) | undefined;
  /** The button sends the form around it. */
  readonly sendsForm?: boolean | undefined;
  /** An answer is awaited, so the button is not available. It stays in the page and keeps the focus. */
  readonly waiting?: boolean | undefined;
  /** What the button does cannot be done now. It stays in the page and keeps the focus. */
  readonly unavailable?: boolean | undefined;
  /** The accessible name, where what the button says is not enough without its surroundings. */
  readonly name?: string | undefined;
  /** The id of the element that describes the button. */
  readonly describedBy?: string;
}

export function Button(props: ButtonProps): JSX.Element {
  return (
    <button
      type={props.sendsForm === true ? "submit" : "button"}
      class={props.variant ?? "quiet"}
      aria-label={props.name}
      aria-describedby={props.describedBy}
      aria-disabled={props.unavailable === true ? true : props.waiting}
      onClick={props.press}
    >
      {props.children}
    </button>
  );
}
