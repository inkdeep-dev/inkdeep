import { describe, expect, it } from "vitest";

import { rarityClasses, rarityLabel } from "./rarity";

describe("rarityLabel", () => {
  it("title-cases every rarity", () => {
    expect(rarityLabel("common")).toBe("Common");
    expect(rarityLabel("uncommon")).toBe("Uncommon");
    expect(rarityLabel("rare")).toBe("Rare");
    expect(rarityLabel("epic")).toBe("Epic");
    expect(rarityLabel("legendary")).toBe("Legendary");
  });

  it("falls back to common when the value is missing", () => {
    expect(rarityLabel(null)).toBe("Common");
    expect(rarityLabel(undefined)).toBe("Common");
    expect(rarityLabel("mythic" as never)).toBe("Common");
  });
});

describe("rarityClasses", () => {
  it("gives every rarity its own accent", () => {
    const all = (["common", "uncommon", "rare", "epic", "legendary"] as const).map(
      rarityClasses,
    );
    expect(new Set(all).size).toBe(all.length);
  });

  it("falls back to common when the value is missing", () => {
    expect(rarityClasses(null)).toBe(rarityClasses("common"));
  });
});
