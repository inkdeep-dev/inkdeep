import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  isValidRunId,
  readRecentRuns,
  rememberRun,
  removeRecentRun,
  writeRecentRuns,
} from "./recentRuns";
import type { GameState, RecentRun } from "../types/game";

const KEY = "inkdeep.recentRuns";
const UUID = (index: number) => `00000000-0000-4000-8000-${String(index).padStart(12, "0")}`;

const state = (index: number, overrides: Partial<GameState> = {}): GameState => ({
  uuid: UUID(index),
  mode: "fun",
  heroName: `Hero ${index}`,
  scenarioDescription: "Secret premise",
  characterDescription: "Secret hero",
  items: [{ id: "item", name: "Secret item", description: "Secret", rarity: "rare", kind: "tool" }],
  maxRerolls: 3,
  currentRerolls: 0,
  canReroll: false,
  characterOptionSetId: "characters",
  currentFloor: index,
  maxFloors: 10,
  lastOutcome: "Secret outcome",
  ...overrides,
});

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("recent runs storage", () => {
  it("orders newest first and caps the list at five", () => {
    const runs: RecentRun[] = Array.from({ length: 7 }, (_, index) => ({
      uuid: UUID(index),
      heroName: `Hero ${index}`,
      mode: "fantasy",
      currentFloor: 1,
      maxFloors: 10,
      updatedAt: 100 + index,
    }));
    writeRecentRuns(runs);

    const read = readRecentRuns();

    expect(read.map((run) => run.heroName)).toEqual([
      "Hero 6",
      "Hero 5",
      "Hero 4",
      "Hero 3",
      "Hero 2",
    ]);
  });

  it("refreshes an existing run and stores only ids and labels", () => {
    vi.spyOn(Date, "now").mockReturnValue(999);
    rememberRun(state(1));
    rememberRun(state(2));

    const stored = rememberRun(state(1, { currentFloor: 4 }));

    expect(stored[0]).toMatchObject({
      uuid: UUID(1),
      heroName: "Hero 1",
      mode: "fun",
      currentFloor: 4,
      maxFloors: 10,
      updatedAt: 999,
    });
    const raw = JSON.parse(window.localStorage.getItem(KEY) ?? "[]");
    expect(raw).toHaveLength(2);
    for (const entry of raw) {
      expect(Object.keys(entry).sort()).toEqual([
        "currentFloor",
        "heroName",
        "maxFloors",
        "mode",
        "updatedAt",
        "uuid",
      ]);
    }
    expect(window.localStorage.getItem(KEY)).not.toContain("Secret");
  });

  it("ignores corrupt JSON and invalid entries", () => {
    window.localStorage.setItem(KEY, "{not json");
    expect(readRecentRuns()).toEqual([]);

    window.localStorage.setItem(
      KEY,
      JSON.stringify([
        { uuid: "not-a-uuid", heroName: "Bad", mode: "fun", currentFloor: 1, maxFloors: 2, updatedAt: 1 },
        { uuid: UUID(1), heroName: "Good", mode: "fantasy", currentFloor: 2, maxFloors: 3, updatedAt: 2 },
      ]),
    );
    expect(readRecentRuns().map((run) => run.heroName)).toEqual(["Good"]);
  });

  it("falls back cleanly when storage is denied", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("denied");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });

    expect(readRecentRuns()).toEqual([]);
    expect(() => rememberRun(state(1))).not.toThrow();
    expect(rememberRun(state(1))).toEqual([]);
    expect(() => removeRecentRun(UUID(1))).not.toThrow();
    expect(isValidRunId(UUID(1))).toBe(true);
    expect(isValidRunId("not-a-uuid")).toBe(false);
  });
});
