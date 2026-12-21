import type { BrowserHistory } from "./logic";

function depthOf(state: unknown): number | null {
  if (typeof state === "object" && state !== null && "depth" in state && typeof state.depth === "number") {
    return state.depth;
  }
  return null;
}

/** The history of a window, as the logic uses it. Each entry that the app writes holds its depth. */
export function browserHistory({ history, location }: Pick<Window, "history" | "location">): BrowserHistory {
  return {
    entry: () => ({ path: location.pathname, depth: depthOf(history.state) }),
    push: (path, depth) => {
      history.pushState({ depth }, "", path);
    },
    replace: (path, depth) => {
      history.replaceState({ depth }, "", path);
    },
    go: (delta) => {
      history.go(delta);
    },
  };
}
