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
    quotaNotice: null,
  byok: null,
  byokRemembered: false,
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
    setGameMode: vi.fn(),
    setCurrentScreen: vi.fn(),
    startGame: vi.fn(),
    setGameState: vi.fn(),
    rerollCharacters: vi.fn(),
    selectCharacter: vi.fn(),
    makeChoice: vi.fn().mockResolvedValue(true),
    nextFloor: vi.fn().mockResolvedValue(true),
    purchaseItem: vi.fn().mockResolvedValue(true),
    useItem: vi.fn().mockResolvedValue(true),
    recentRuns: [],
    continueRun: vi.fn().mockResolvedValue(true),
    forgetRun: vi.fn(),
    startOver: vi.fn(),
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
    expect(grids[0]).toHaveTextContent("−1");
    expect(grids[1]).toHaveTextContent("+3");
    // Both options are comparable side by side.
    expect(grids[0]).toHaveTextContent("+2");
    expect(grids[1]).toHaveTextContent("−1");
  });

  it("shows signed modifiers beside each score without brackets", () => {
    renderScreen({});

    const [first] = screen.getAllByLabelText("Ability scores");

    expect(first).toHaveTextContent("−1");
    expect(first).not.toHaveTextContent("(−1)");
    expect(screen.getAllByTitle("Bonus on a twenty-sided die check")).toHaveLength(12);
  });

  it("marks only the strongest ability when it is unique", () => {
    renderScreen({});

    const [first] = screen.getAllByLabelText("Ability scores");

    expect(first.querySelector('[data-stat="dexterity"]')).toHaveAttribute(
      "data-highest",
      "true",
    );
    expect(first.querySelectorAll("[data-highest]")).toHaveLength(1);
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
    expect(grids[2]).toHaveTextContent("+3");
  });
});

describe("CharacterScreen hero titles", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("uses the archetype name as the title and drops the prefix from the body", () => {
    renderScreen({
      characters: ["Rogue: A patient archivist.", "Bard: A retired duelist."],
    });

    expect(screen.getByRole("heading", { name: "Rogue" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Bard" })).toBeInTheDocument();
    expect(screen.getByText("A patient archivist.")).toBeInTheDocument();
    expect(screen.queryByText(/^Rogue:/)).toBeNull();
  });

  it("falls back to a numbered title when there is no prefix", () => {
    renderScreen({ characters: ["A patient archivist."] });

    expect(screen.getByRole("heading", { name: "Hero 1" })).toBeInTheDocument();
    expect(screen.getByText("A patient archivist.")).toBeInTheDocument();
  });
});

describe("CharacterScreen hero descriptors", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("labels known archetypes with their role", () => {
    renderScreen({
      characters: ["Rogue: A patient archivist.", "Cleric: A retired duelist."],
    });

    expect(screen.getByText("Shadow Infiltrator")).toBeInTheDocument();
    expect(screen.getByText("Holy Warrior")).toBeInTheDocument();
  });

  it("derives a role from the strongest ability for unknown heroes", () => {
    renderScreen({
      characters: ["A patient archivist."],
      characterStats: [statsFor(16, 8)],
    });

    expect(screen.getByText("Frontline Fighter")).toBeInTheDocument();
  });
});
