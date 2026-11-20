import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AdventureScreen } from "./AdventureScreen";
import type { GameContextType, GameState, Rarity } from "../../types/game";

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock("../../contexts/GameContext", () => ({
  useGame: () => context.game,
}));

const gameState = (overrides: Partial<GameState> = {}): GameState => ({
  uuid: "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  mode: "fantasy",
  heroName: "Mira",
  scenarioDescription: "A monastery above the clouds.",
  characterDescription: "A patient archivist.",
  items: [],
  maxRerolls: 3,
  currentRerolls: 3,
  scenarioOptionSetId: "scenarios",
  characterOptionSetId: "characters",
  currentFloor: 2,
  maxFloors: 10,
  adventureText: "A rusted bridge groans above a bottomless chasm.",
  encounterType: "combat",
  options: ["Cross carefully", "Cut the ropes", "Call out"],
  isGameComplete: false,
  encounterResolved: false,
  ...overrides,
});

const renderScreen = (state: Partial<GameState>) => {
  const game: GameContextType = {
    gameState: gameState(state),
    gameMode: "fantasy",
    currentScreen: "adventure",
    rateLimitedUntil: null,
    setGameMode: vi.fn(),
    setCurrentScreen: vi.fn(),
    startGame: vi.fn(),
    setGameState: vi.fn(),
    rerollScenarios: vi.fn(),
    rerollCharacters: vi.fn(),
    selectScenario: vi.fn(),
    selectCharacter: vi.fn(),
    makeChoice: vi.fn().mockResolvedValue(true),
    nextFloor: vi.fn().mockResolvedValue(true),
    startOver: vi.fn(),
  };
  context.game = game;
  return render(<AdventureScreen />);
};

describe("AdventureScreen rarity badge", () => {
  beforeEach(() => {
    context.game = null;
  });

  it.each([
    ["common", "Common"],
    ["uncommon", "Uncommon"],
    ["rare", "Rare"],
    ["epic", "Epic"],
    ["legendary", "Legendary"],
  ] as [Rarity, string][])("names a %s encounter in text", (rarity, label) => {
    renderScreen({ eventRarity: rarity });

    expect(screen.getByText(label)).toBeVisible();
    expect(document.querySelector(`[data-rarity="${rarity}"]`)).not.toBeNull();
  });

  it("labels the badge as the encounter rarity for assistive technology", () => {
    renderScreen({ eventRarity: "epic" });

    const badge = document.querySelector('[data-rarity="epic"]');

    expect(badge).toHaveTextContent("Encounter rarity:");
    expect(badge).toHaveTextContent("Epic");
  });

  it("omits the badge when the API sends no rarity", () => {
    renderScreen({ eventRarity: null });

    expect(document.querySelector("[data-rarity]")).toBeNull();
  });

  it("omits the badge once the adventure is complete", () => {
    renderScreen({ eventRarity: "legendary", isGameComplete: true });

    expect(document.querySelector("[data-rarity]")).toBeNull();
    expect(screen.getByText("Epilogue")).toBeInTheDocument();
  });
});
