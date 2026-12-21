import { render, screen } from "@testing-library/preact";
import { expect, test } from "vitest";

import { Figure } from "./Figure";

test("a figure says its value, and gives each digit a place of its own, so the digits keep their place", () => {
  render(
    <>
      <p id="label">Reading time</p>
      <Figure value="1:02:05" role="timer" labelledBy="label" />
    </>,
  );
  const figure = screen.getByRole("timer", { name: "Reading time" });

  expect(figure.textContent).toBe("1:02:05");
  expect(Array.from(figure.querySelectorAll(".digit")).map((digit) => digit.textContent)).toEqual([
    "1",
    "0",
    "2",
    "0",
    "5",
  ]);
});
