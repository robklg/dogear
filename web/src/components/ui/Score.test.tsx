import { render, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import { Score } from "./Score";

test("an arrived score is told as one sentence, with its figure set apart and a line filled to it", () => {
  const { container } = render(<Score message="assessmentScore" score="70" />);

  const region = screen.getByRole("status");
  expect(region.textContent).toBe("Your score: 70 out of 100.");
  expect(Array.from(region.querySelectorAll(".digit")).map((digit) => digit.textContent)).toEqual(["7", "0"]);
  const fill = container.querySelector<HTMLElement>(".line > .fill");
  expect(fill?.style.width).toBe("70%");
  expect(container.querySelector(".line")?.getAttribute("aria-hidden")).toBe("true");
});

test("a score that is awaited is told as on its way, with an empty line", () => {
  const { container } = render(<Score message="assessmentAwaited" score="" />);

  expect(screen.getByRole("status").textContent).toBe("Your score is on its way…");
  expect(container.querySelector<HTMLElement>(".line > .fill")?.style.width).toBe("0%");
});

test("without a score to tell, the region stays in the page and is empty", () => {
  render(<Score message={null} score="" />);

  expect(screen.getByRole("status").textContent).toBe("");
});

test("the region is one element while the score arrives, so that it is announced", () => {
  const { rerender } = render(<Score message="assessmentAwaited" score="" />);
  const region = screen.getByRole("status");

  rerender(<Score message="assessmentScore" score="70" />);

  expect(screen.getByRole("status")).toBe(region);
});
