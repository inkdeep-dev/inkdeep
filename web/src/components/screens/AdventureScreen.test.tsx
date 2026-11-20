import { fireEvent, render, screen } from "@testing-library/react";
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

const statBlock = {
  strength: 8,
  dexterity: 15,
  constitution: 13,
  intelligence: 14,
  wisdom: 10,
  charisma: 12,
};

describe("AdventureScreen ability scores", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("keeps the scores behind a collapsed toggle below the hero text", () => {
    const { container } = renderScreen({ stats: statBlock });

    const details = container.querySelector("details");

    expect(details).not.toBeNull();
    expect(details).not.toHaveAttribute("open");
    expect(screen.getByText("Ability scores")).toBeInTheDocument();
    expect(screen.getByText(/Your Hero:/)).toBeInTheDocument();
  });

  it("reveals the scores with modifiers when the toggle is activated", () => {
    const { container } = renderScreen({ stats: statBlock });
    const details = container.querySelector("details") as HTMLDetailsElement;

    fireEvent.click(screen.getByText("Ability scores"));

    expect(details.open).toBe(true);
    expect(screen.getByLabelText("Ability scores")).toHaveTextContent("15 (+2)");
  });

  it("omits the toggle before a hero is chosen", () => {
    renderScreen({ stats: null });

    expect(screen.queryByText("Ability scores")).toBeNull();
    expect(screen.queryByLabelText("Ability scores")).toBeNull();
  });

  it("tags each suggested option with the ability it checks", () => {
    renderScreen({
      stats: statBlock,
      optionStats: ["dexterity", "strength", null],
    });

    const buttons = screen.getAllByRole("button");
    const tags = document.querySelectorAll("[data-stat]");

    expect(buttons.length).toBeGreaterThanOrEqual(3);
    expect(Array.from(tags).map((tag) => tag.getAttribute("data-stat"))).toEqual([
      "dexterity",
      "strength",
    ]);
    // The chip names the ability in text, not just by colour.
    expect(tags[0]).toHaveTextContent("Dexterity");
    expect(tags[1]).toHaveTextContent("Strength");
  });

  it("leaves free-form options untagged", () => {
    renderScreen({ stats: statBlock, optionStats: [] });

    expect(document.querySelector("[data-stat]")).toBeNull();
  });
});

describe("AdventureScreen coin balance", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows the player's coins in the top row next to Start over", () => {
    renderScreen({ coins: 42 });

    const indicator = screen.getByTestId("coin-indicator");

    expect(indicator).toHaveTextContent("42");
    expect(indicator.compareDocumentPosition(screen.getByRole("button", { name: "Start over" }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING
    );
  });

  it("treats a missing balance as zero", () => {
    renderScreen({});

    expect(screen.getByTestId("coin-count")).toHaveTextContent("0");
  });
});

describe("AdventureScreen health", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows the hero's remaining health as text", () => {
    renderScreen({ health: 4, maxHealth: 6 });

    const indicator = screen.getByTestId("health-indicator");

    expect(screen.getByTestId("health-value")).toHaveTextContent("4");
    expect(screen.getByTestId("health-max")).toHaveTextContent("6");
    expect(indicator).toHaveAccessibleName("Health 4 of 6");
  });

  it("keeps the health indicator next to the coin balance", () => {
    renderScreen({ coins: 7, health: 3, maxHealth: 6 });

    const coins = screen.getByTestId("coin-indicator");
    const health = screen.getByTestId("health-indicator");

    expect(coins.compareDocumentPosition(health)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(health.compareDocumentPosition(screen.getByRole("button", { name: "Start over" }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING
    );
  });
});
