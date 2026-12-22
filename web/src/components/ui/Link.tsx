import type { ComponentChildren, JSX } from "preact";

interface LinkProps {
  /** Where the link leads, for a browser that opens it in a tab of its own. */
  readonly href: string;
  /** Show the screen of the link in this tab. */
  readonly open: () => void;
  /** An outline, plain text, the initial of the account in a circle, or the place of a cover in the grid. */
  readonly variant?: "quiet" | "text" | "account" | "tile";
  /** The accessible name, where what the link shows is not enough. */
  readonly name?: string;
  /** The link leads to the screen that the person is on. */
  readonly current?: boolean;
  readonly children: ComponentChildren;
}

function hasModifier(event: MouseEvent): boolean {
  return event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
}

function isPlainClick(event: MouseEvent): boolean {
  return !event.defaultPrevented && event.button === 0 && !hasModifier(event);
}

/**
 * A way to another screen of the app. A plain click shows the screen without
 * loading the page; a click that asks for a tab or a window of its own is left
 * to the browser.
 */
export function Link({ href, open, variant, name, current, children }: LinkProps): JSX.Element {
  return (
    <a
      href={href}
      class={variant ?? "quiet"}
      aria-label={name}
      aria-current={current === true ? "page" : undefined}
      onClick={(event) => {
        if (isPlainClick(event)) {
          event.preventDefault();
          open();
        }
      }}
    >
      {children}
    </a>
  );
}
