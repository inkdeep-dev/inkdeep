import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CoinIndicator } from "./CoinIndicator";

describe("CoinIndicator", () => {
  it("shows the balance as text next to the coin glyph", () => {
    render(<CoinIndicator coins={12} />);

    expect(screen.getByTestId("coin-count")).toHaveTextContent("12");
    expect(screen.getByTestId("coin-indicator")).toHaveTextContent("coins");
  });

  it("announces the balance as a polite status", () => {
    render(<CoinIndicator coins={3} />);

    const indicator = screen.getByRole("status");

    // role="status" already implies a polite live region.
    expect(indicator).toHaveAttribute("role", "status");
    expect(indicator.textContent).toContain("3");
    expect(indicator.textContent).toContain("coins");
  });

  it("treats the coin glyph as decoration so screen readers do not read it out", () => {
    render(<CoinIndicator coins={1} />);

    expect(screen.getByTestId("coin-icon")).toHaveAttribute("aria-hidden", "true");
  });

  it("falls back to zero when no balance is known", () => {
    render(<CoinIndicator />);

    expect(screen.getByTestId("coin-count")).toHaveTextContent("0");
  });
});
