import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatBadge } from "./StatBadge";
import { StatBlock } from "./StatBlock";
import type { Stats } from "../types/game";

const block = (overrides: Partial<Stats> = {}): Stats => ({
  strength: 12,
  dexterity: 12,
  constitution: 12,
  intelligence: 12,
  wisdom: 12,
  charisma: 12,
  ...overrides,
});

describe("StatBadge", () => {
  it("names the ability the option checks in text", () => {
    render(<StatBadge stat="dexterity" />);

    const badge = document.querySelector('[data-stat="dexterity"]');

    expect(badge).toHaveTextContent("Dexterity");
    expect(badge).toHaveTextContent("Checks with");
  });
});

describe("StatBlock", () => {
  it("lists the six abilities with their scores and modifiers", () => {
    render(<StatBlock stats={block({ strength: 16, charisma: 8 })} />);

    const list = screen.getByLabelText("Ability scores");

    expect(Array.from(list.querySelectorAll("dt")).map((term) => term.textContent)).toEqual([
      "Strength",
      "Dexterity",
      "Constitution",
      "Intelligence",
      "Wisdom",
      "Charisma",
    ]);
    expect(list).toHaveTextContent("16 (+3)");
    expect(list).toHaveTextContent("8 (−1)");
    expect(list).toHaveTextContent("12 (+1)");
  });

  it("explains each ability through a tooltip", () => {
    render(<StatBlock stats={block()} />);

    expect(screen.getByTitle("Speed, balance, and finesse")).toBeInTheDocument();
  });

  it("falls back to a neutral score when the payload omits an ability", () => {
    render(<StatBlock stats={{ strength: 16 } as Stats} />);

    const dexterity = document.querySelector('[data-stat-value="dexterity"]');

    expect(dexterity).toHaveTextContent("10");
  });
});
