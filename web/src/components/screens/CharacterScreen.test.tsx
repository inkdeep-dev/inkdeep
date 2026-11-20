import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CharacterScreen } from "./CharacterScreen";
import type { GameContextType, GameState, Stats } from "../../types/game";

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock("../../contexts/GameContext", () => ({
  useGame: () => context.game,
}));

const statsFor = (strength: number, dexterity: number): Stats => ({
  strength,
  dexterity,
  constitution: 12,
  intelligence: 12,
  wisdom: 12,
  charisma: 12,
});

const gameState = (overrides: Partial<GameState> = {}): GameState => ({
  uuid: "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  mode: "fantasy",
  heroName: "Mira",
  scenarioDescription: "A monastery above the clouds.",
  characterDescription: "",
  items: [],
  maxRerolls: 3,
  currentRerolls: 3,
  scenarioOptionSetId: "scenarios",
  characterOptionSetId: "characters",
  characters: ["A patient archivist.", "A retired duelist."],
  characterStats: [statsFor(8, 15), statsFor(16, 8)],
  currentFloor: 0,
  maxFloors: 10,
  isGameComplete: false,
  ...overrides,
});

const renderScreen = (state: Partial<GameState>) => {
  const game: GameContextType = {
    gameState: gameState(state),
    gameMode: "fantasy",
    currentScreen: "character",
    rateLimitedUntil: null,
    isWaiting: false,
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
    purchaseItem: vi.fn().mockResolvedValue(true),
    startOver: vi.fn(),
    collectMinigameCoins: vi.fn(),
  };
  context.game = game;
  return render(<CharacterScreen />);
};

describe("CharacterScreen ability scores", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows a score grid for every hero option", () => {
    renderScreen({});

    const grids = screen.getAllByLabelText("Ability scores");

    expect(grids).toHaveLength(2);
    expect(grids[0]).toHaveTextContent("d20 −1");
    expect(grids[1]).toHaveTextContent("d20 +3");
    // Both options are comparable side by side.
    expect(grids[0]).toHaveTextContent("d20 +2");
    expect(grids[1]).toHaveTextContent("d20 −1");
  });

  it("keeps the roll bonus labelled rather than bracketed", () => {
    renderScreen({});

    const [first] = screen.getAllByLabelText("Ability scores");

    expect(first).toHaveTextContent("d20 −1");
    expect(first).not.toHaveTextContent("(−1)");
  });

  it("omits the score grid when the API sends no stats", () => {
    renderScreen({ characterStats: undefined });

    expect(screen.queryByLabelText("Ability scores")).toBeNull();
    expect(screen.getAllByRole("button", { name: "Become This Hero" })).toHaveLength(2);
  });

  it("keeps the grid aligned with the option list", () => {
    renderScreen({
      characters: ["One.", "Two.", "Three."],
      characterStats: [statsFor(8, 8), statsFor(10, 10), statsFor(16, 16)],
    });

    const grids = screen.getAllByLabelText("Ability scores");

    expect(grids).toHaveLength(3);
    expect(grids[2]).toHaveTextContent("d20 +3");
  });
});
