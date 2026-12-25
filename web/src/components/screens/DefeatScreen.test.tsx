import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DefeatScreen } from "./DefeatScreen";
import type { GameContextType, GameState } from "../../types/game";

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
  characterOptionSetId: "characters",
  currentFloor: 3,
  maxFloors: 10,
  adventureText: "The bridge gives way.",
  isGameComplete: false,
  isGameOver: true,
  health: 0,
  maxHealth: 6,
  coins: 12,
  lastOutcome: "The ropes part and the bridge falls into the dark.",
  ...overrides,
});

const makeContext = (overrides: Partial<GameContextType> = {}): GameContextType => ({
  gameState: gameState(),
  gameMode: "fantasy",
  currentScreen: "defeat",
  rateLimitedUntil: null,
  quotaNotice: null,
  byok: null,
  byokRemembered: false,
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
  startGame: vi.fn().mockResolvedValue(undefined),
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
  ...overrides,
});

const renderScreen = (overrides: Partial<GameContextType> = {}) => {
  const game = makeContext(overrides);
  context.game = game;
  return { ...render(<DefeatScreen />), game };
};

describe("DefeatScreen", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("summarises the run", () => {
    renderScreen();

    expect(screen.getByTestId("defeat-title")).toHaveTextContent("You have fallen");
    expect(screen.getByTestId("defeat-outcome")).toHaveTextContent(
      "The ropes part and the bridge falls into the dark."
    );
    const summary = screen.getByTestId("defeat-summary");
    expect(summary).toHaveTextContent("Mira");
    expect(summary).toHaveTextContent("3 of 10");
    expect(summary).toHaveTextContent("12");
  });

  it("counts the items found on the run", () => {
    renderScreen({
      gameState: gameState({
        items: [
          {
            id: "a",
            name: "Traveler's Cloak",
            description: "Warm.",
            rarity: "common",
            kind: "tool",
          },
          {
            id: "b",
            name: "Oathblade",
            description: "Heavy.",
            rarity: "epic",
            kind: "weapon",
          },
        ],
      }),
    });

    expect(screen.getByTestId("defeat-summary")).toHaveTextContent("Items found");
    expect(screen.getByTestId("defeat-summary")).toHaveTextContent("2");
  });

  it("starts a fresh game with the same hero", async () => {
    const { game } = renderScreen();

    fireEvent.click(screen.getByTestId("restart-button"));

    await waitFor(() =>
      expect(game.startGame).toHaveBeenCalledWith({ mode: "fantasy", heroName: "Mira" })
    );
  });

  it("returns to the landing screen when the player backs out", () => {
    const { game } = renderScreen();

    fireEvent.click(screen.getByTestId("defeat-home-button"));

    expect(game.startOver).toHaveBeenCalledTimes(1);
  });

  it("does not offer another action during a restart", async () => {
    let finish: () => void = () => {};
    const startGame = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          finish = resolve;
        })
    );
    renderScreen({ startGame });

    fireEvent.click(screen.getByTestId("restart-button"));

    expect(screen.getByTestId("restart-button")).toBeDisabled();
    finish();
    await waitFor(() => expect(screen.getByTestId("restart-button")).not.toBeDisabled());
  });

  it("renders nothing without a game", () => {
    context.game = makeContext({ gameState: null });
    const { container } = render(<DefeatScreen />);

    expect(container).toBeEmptyDOMElement();
  });
});
