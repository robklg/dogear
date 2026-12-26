/** Wait one task, so that Preact has drawn what the update changed. */
async function drawn(): Promise<void> {
  await new Promise<void>((resolve) => {
    setTimeout(resolve, 0);
  });
}

/** The device has not asked for reduced motion, and the browser can move one screen into the next. */
function canMove(): boolean {
  const known = typeof window.matchMedia === "function";
  const wanted = known && window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
  return wanted && typeof document.startViewTransition === "function";
}

/**
 * Change the screen, or which book is current. Where the browser can move a
 * book from its place before to its place after, the change happens inside a
 * view transition. Where the device asks for reduced motion, nothing moves.
 */
export function changeScreen(update: () => void): void {
  if (!canMove()) {
    update();
    return;
  }
  document.startViewTransition(async () => {
    update();
    await drawn();
  });
}
