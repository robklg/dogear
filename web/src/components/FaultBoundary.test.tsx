import { render, screen } from "@testing-library/preact";
import type { JSX } from "preact";
import { expect, test, vi } from "vitest";

import { takeFaults } from "../logic";
import { press, said } from "../test/app";
import { FaultBoundary } from "./FaultBoundary";

function Broken(): JSX.Element {
  throw new TypeError("Bookworm");
}

test("FAULT-001 a screen that cannot be rendered gives way to the fault and the way to reload", () => {
  const reload = vi.fn<() => void>();

  render(
    <FaultBoundary reload={reload}>
      <Broken />
    </FaultBoundary>,
  );

  expect(said().alerts).toEqual(["Something went wrong in the app."]);
  press("Reload the page");
  expect(reload).toHaveBeenCalledOnce();
  expect(takeFaults()).toEqual([expect.objectContaining({ kind: "uncaught", error: "TypeError" })]);
});

test("a screen that renders is shown", () => {
  render(
    <FaultBoundary reload={() => undefined}>
      <button type="button">x</button>
    </FaultBoundary>,
  );

  expect(screen.getByRole("button")).toBeDefined();
  expect(said().alerts).toEqual([]);
});
