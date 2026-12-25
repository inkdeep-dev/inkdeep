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
  stat: null,
  improvisation: 0,
  rolls: [14],
  flourish: false,
  note: "",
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

  it.each([
    [roll({ total: 16, success: true }), "16 meets or beats DC 12."],
    [roll({ die: 3, total: 5, success: false }), "5 falls short of DC 12."],
    [
      roll({ die: 20, total: 22, success: true, critical: true }),
      "Natural 20 always succeeds.",
    ],
    [
      roll({ die: 1, total: 3, success: false, critical: true }),
      "Natural 1 always fails.",
    ],
  ])("explains the verdict in words (%#)", (result, expected) => {
    render(<RollIndicator roll={result} />);

    expect(screen.getByTestId("roll-explanation")).toHaveTextContent(expected);
  });

  it("uses a minus sign for negative modifiers", () => {
    render(
      <RollIndicator roll={roll({ modifier: -1, total: 13, success: true })} />,
    );

    expect(screen.getByText("d20 14 −1 = 13 vs DC 12")).toBeInTheDocument();
  });

  it("shows the ability and the improvisation bonus behind a free-text roll", () => {
    render(
      <RollIndicator
        roll={roll({
          die: 11,
          modifier: 2,
          total: 13,
          stat: "dexterity",
          improvisation: 2,
          note: "Clever and rooted in the scene.",
        })}
      />,
    );

    expect(screen.getByTestId("roll-stat")).toHaveTextContent("Dexterity");
    expect(screen.getByTestId("roll-improvisation")).toHaveTextContent(
      "Improvised +2",
    );
    expect(screen.getByTestId("roll-note")).toHaveTextContent(
      "Clever and rooted in the scene.",
    );
    expect(screen.getByTestId("roll-flip")).toHaveTextContent(
      "Improvisation flipped this roll.",
    );
  });

  it("splits the ability modifier from the improvisation bonus", () => {
    render(
      <RollIndicator
        roll={roll({
          die: 9,
          modifier: 5,
          total: 14,
          dc: 12,
          stat: "wisdom",
          improvisation: 2,
        })}
      />,
    );

    expect(
      screen.getByText("d20 9 +3 +2 improv = 14 vs DC 12"),
    ).toBeInTheDocument();
  });

  it("does not credit natural 1s and 20s to improvisation", () => {
    render(
      <RollIndicator
        roll={roll({
          die: 20,
          modifier: 2,
          total: 22,
          dc: 25,
          improvisation: 4,
          success: true,
          critical: true,
        })}
      />,
    );

    expect(screen.queryByTestId("roll-flip")).not.toBeInTheDocument();
  });

  it("reveals the die, modifier, and verdict in stages when asked", () => {
    const { rerender } = render(<RollIndicator roll={roll()} revealStep={0} />);

    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.queryByText("d20 14 +2 = 16 vs DC 12")).toBeNull();
    expect(screen.queryByTestId("roll-verdict")).toBeNull();

    rerender(<RollIndicator roll={roll()} revealStep={1} />);
    expect(screen.getByText("d20 14 +2 = 16 vs DC 12")).toBeInTheDocument();
    expect(screen.queryByTestId("roll-verdict")).toBeNull();

    rerender(<RollIndicator roll={roll()} revealStep={2} />);
    expect(screen.getByTestId("roll-verdict")).toHaveTextContent("Success");
  });

  it("shows the discarded die before the replacement on a staged reroll", () => {
    const from = roll({ die: 4, total: 6, success: false });
    const { rerender } = render(
      <RollIndicator roll={roll({ die: 17, total: 19 })} rerolledFrom={from} revealStep={0} />,
    );

    expect(screen.getByTestId("discarded-die")).toHaveTextContent("Discarded die: 4");
    expect(screen.queryByText("d20 17 +2 = 19 vs DC 12")).toBeNull();

    rerender(
      <RollIndicator roll={roll({ die: 17, total: 19 })} rerolledFrom={from} revealStep={1} />,
    );
    expect(screen.queryByTestId("discarded-die")).toBeNull();
    expect(screen.getByText("d20 17 +2 = 19 vs DC 12")).toBeInTheDocument();
    expect(screen.queryByTestId("roll-rerolled")).toBeNull();

    rerender(
      <RollIndicator roll={roll({ die: 17, total: 19 })} rerolledFrom={from} revealStep={2} />,
    );
    expect(screen.getByTestId("roll-rerolled")).toHaveTextContent("Rerolled: 4 → 17");
  });

  it("shows both dice and the kept die for a Flourish", () => {
    render(
      <RollIndicator
        roll={roll({
          die: 17,
          modifier: 2,
          total: 19,
          rolls: [4, 17],
          flourish: true,
        })}
      />,
    );

    expect(screen.getByText("2d20 4, 17 keep 17 +2 = 19 vs DC 12")).toBeInTheDocument();
    expect(screen.getByTestId("roll-flourish")).toHaveTextContent("Flourish");
    expect(
      screen.getByRole("group", {
        name: "Dice roll: 2d20 rolled 4 and 17, kept 17, +2 modifier, total 19 against difficulty 12. Success.",
      }),
    ).toBeInTheDocument();
  });
});
