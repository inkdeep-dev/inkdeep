import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RollIndicator } from "./RollIndicator";
import { rollVerdict } from "../utils/rolls";
import type { RollResult } from "../types/game";

const roll = (overrides: Partial<RollResult> = {}): RollResult => ({
  die: 14,
  modifier: 2,
  total: 16,
  dc: 12,
  success: true,
  critical: false,
  ...overrides,
});

describe("rollVerdict", () => {
  it("names a natural 20 a critical success", () => {
    expect(rollVerdict(roll({ die: 20, total: 22 }))).toBe("Critical success");
  });

  it("names a natural 1 a critical failure", () => {
    expect(rollVerdict(roll({ die: 1, total: 3, success: false }))).toBe(
      "Critical failure",
    );
  });

  it("uses success and setback for the rest", () => {
    expect(rollVerdict(roll())).toBe("Success");
    expect(rollVerdict(roll({ die: 4, total: 6, success: false }))).toBe("Setback");
  });
});

describe("RollIndicator", () => {
  it("shows the die, the arithmetic, and the verdict as text", () => {
    render(<RollIndicator roll={roll()} />);

    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.getByText("d20 14 +2 = 16 vs DC 12")).toBeInTheDocument();
    expect(screen.getByText("Success")).toBeInTheDocument();
  });

  it("describes the whole roll for assistive technology", () => {
    render(<RollIndicator roll={roll({ die: 3, total: 5, success: false })} />);

    expect(
      screen.getByRole("group", {
        name: "Dice roll: d20 rolled 3, +2 modifier, total 5 against difficulty 12. Setback.",
      }),
    ).toBeInTheDocument();
  });

  it("uses a minus sign for negative modifiers", () => {
    render(
      <RollIndicator roll={roll({ modifier: -1, total: 13, success: true })} />,
    );

    expect(screen.getByText("d20 14 −1 = 13 vs DC 12")).toBeInTheDocument();
  });
});
