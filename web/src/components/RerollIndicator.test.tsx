import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RerollIndicator } from "./RerollIndicator";

describe("RerollIndicator", () => {
  it("shows the remaining budget and its total", () => {
    render(<RerollIndicator remaining={2} max={3} />);

    expect(screen.getByTestId("rerolls-remaining")).toHaveTextContent("2");
    expect(screen.getByTestId("reroll-indicator")).toHaveTextContent("2/3");
  });

  it("exposes the full budget to assistive technology", () => {
    render(<RerollIndicator remaining={1} max={3} />);

    expect(screen.getByRole("status")).toHaveAttribute(
      "aria-label",
      "Rerolls remaining: 1 of 3",
    );
  });

  it("keeps the dice glyph decorative", () => {
    render(<RerollIndicator remaining={0} max={3} />);

    const indicator = screen.getByTestId("reroll-indicator");
    expect(indicator.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(indicator).toHaveAttribute("data-remaining", "0");
  });
});
