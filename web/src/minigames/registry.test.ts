import { describe, expect, it } from "vitest";

import { MINIGAMES, nextMinigame } from "./registry";

describe("minigame registry", () => {
  it("registers at least the falling coins game", () => {
    expect(MINIGAMES.length).toBeGreaterThan(0);
    expect(MINIGAMES[0].id).toBe("falling-coins");
    expect(MINIGAMES[0].durationMs).toBe(5_000);
  });

  it("starts at the first game when nothing has played yet", () => {
    expect(nextMinigame(null)).toBe(MINIGAMES[0]);
  });

  it("rotates through every registered game and wraps around", () => {
    let lastId: string | null = null;
    const seen: string[] = [];

    for (let step = 0; step < MINIGAMES.length * 2; step += 1) {
      const game = nextMinigame(lastId);
      seen.push(game.id);
      lastId = game.id;
    }

    expect(seen).toEqual([...MINIGAMES.map((game) => game.id), ...MINIGAMES.map((game) => game.id)]);
  });

  it("falls back to the first game when the last id is unknown", () => {
    expect(nextMinigame("retired-game")).toBe(MINIGAMES[0]);
  });
});
