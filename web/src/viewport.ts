// WebKit, the engine of every browser on an iPhone, ignores
// `interactive-widget=resizes-content`: the on-screen keyboard covers the
// bottom of the page and leaves the layout as it is. The visual viewport
// tells how much of the window the keyboard takes. The page keeps that as
// `--keyboard`, and the action bar of a screen stands above it. Where the
// layout resizes with the keyboard, the viewport is as high as the window
// and the value stays 0.

/** The part of the visual viewport that the app follows. */
export interface FollowedViewport {
  readonly height: number;
  readonly offsetTop: number;
  addEventListener: (type: "resize" | "scroll", listener: () => void) => void;
  removeEventListener: (type: "resize" | "scroll", listener: () => void) => void;
}

/** Keep `--keyboard` on the root element at the height that the keyboard takes. The returned function stops it. */
export function followKeyboard(
  viewport: FollowedViewport,
  window: { readonly innerHeight: number },
  root: { readonly style: { setProperty: (name: string, value: string) => void } },
): () => void {
  const update = (): void => {
    const covered = Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop);
    root.style.setProperty("--keyboard", `${String(covered)}px`);
  };
  update();
  viewport.addEventListener("resize", update);
  viewport.addEventListener("scroll", update);
  return () => {
    viewport.removeEventListener("resize", update);
    viewport.removeEventListener("scroll", update);
  };
}
