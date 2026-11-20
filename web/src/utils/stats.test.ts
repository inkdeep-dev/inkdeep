import { describe, expect, it } from "vitest";

import {
  STATS,
  readStats,
  statDescription,
  statLabel,
  statModifier,
} from "./stats";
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

describe("statLabel", () => {
  it("title-cases every ability", () => {
    expect(STATS.map(statLabel)).toEqual([
      "Strength",
      "Dexterity",
      "Constitution",
      "Intelligence",
      "Wisdom",
      "Charisma",
    ]);
  });
});

describe("statDescription", () => {
  it("explains every ability", () => {
    for (const stat of STATS) {
      expect(statDescription(stat)).not.toBe("");
    }
  });
});

describe("statModifier", () => {
  it("matches the D&D table for the 8-16 range", () => {
    expect(statModifier(8)).toBe(-1);
    expect(statModifier(10)).toBe(0);
    expect(statModifier(11)).toBe(0);
    expect(statModifier(12)).toBe(1);
    expect(statModifier(14)).toBe(2);
    expect(statModifier(16)).toBe(3);
  });
});

describe("readStats", () => {
  it("returns the six abilities in canonical order", () => {
    expect(readStats(block()).map(({ stat }) => stat)).toEqual([...STATS]);
  });

  it("keeps the scores from the payload", () => {
    const stats = readStats(block({ strength: 16, charisma: 8 }));

    expect(stats[0]).toEqual({ stat: "strength", value: 16 });
    expect(stats[5]).toEqual({ stat: "charisma", value: 8 });
  });

  it("falls back to a neutral score for a missing or broken value", () => {
    const partial = { strength: 16 } as Stats;

    expect(readStats(partial).find(({ stat }) => stat === "dexterity")?.value).toBe(10);
    expect(readStats(block({ wisdom: Number.NaN })).at(4)?.value).toBe(10);
  });
});
