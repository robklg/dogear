import { render, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import { Score } from "./Score";

const sixStars = { message: "scoreStars", values: { count: "6" } } as const;

test("SCREEN-031 a score is told as one sentence, with its figure set apart", () => {
  render(<Score line={sixStars} />);

  const region = screen.getByRole("status");
  expect(region.textContent).toBe("You earned 6 stars.");
  expect(Array.from(region.querySelectorAll(".digit")).map((digit) => digit.textContent)).toEqual(["6"]);
});

test("the region is one element while the score arrives, so that it is announced", () => {
  const { rerender } = render(<Score line={null} />);
  const region = screen.getByRole("status");
  expect(region.textContent).toBe("");

  rerender(<Score line={sixStars} />);

  expect(screen.getByRole("status")).toBe(region);
});
