import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SetupScreen } from "./SetupScreen";
import type { GameContextType } from "../../types/game";

const context = vi.hoisted(() => ({ game: null as unknown }));
const getBudget = vi.hoisted(() => vi.fn());

vi.mock("../../contexts/GameContext", () => ({
  useGame: () => context.game,
}));

vi.mock("../../utils/api", () => ({
  gameApi: { getBudget },
}));

const renderScreen = () => {
  const game = {
    gameState: null,
    gameMode: "fantasy",
    currentScreen: "setup",
    rateLimitedUntil: null,
    isWaiting: false,
    setGameMode: vi.fn(),
    setCurrentScreen: vi.fn(),
    startGame: vi.fn(),
  } as unknown as GameContextType;
  context.game = game;
  render(<SetupScreen />);
  return game;
};

describe("SetupScreen hero name", () => {
  beforeEach(() => {
    context.game = null;
    getBudget.mockReset();
    getBudget.mockResolvedValue({
      enabled: true,
      source: "server",
      limit: 5,
      used: 2,
      remaining: 3,
      resetsAt: 1_700_000_000,
      provider: null,
      tokens: {
        enabled: false,
        limit: 0,
        used: 0,
        remaining: null,
        estimatedRuns: null,
      },
    });
  });

  it("offers the free shared key and a personal key", async () => {
    renderScreen();

    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /free demo key/i })
      ).toHaveTextContent("3 demo calls left")
    );
    expect(
      screen.getByRole("button", { name: /your own key/i })
    ).toBeInTheDocument();
  });

  it("opens the personal-key form when the shared budget is spent", async () => {
    getBudget.mockResolvedValue({
      enabled: true,
      source: "server",
      limit: 5,
      used: 5,
      remaining: 0,
      resetsAt: 1_700_000_000,
      provider: null,
      tokens: {
        enabled: false,
        limit: 0,
        used: 0,
        remaining: null,
        estimatedRuns: null,
      },
    });

    renderScreen();

    expect(await screen.findByLabelText("OpenAI key")).toBeInTheDocument();
  });

  it("prefills a default name so a player can embark immediately", () => {
    renderScreen();

    expect(screen.getByLabelText("Hero Name")).toHaveValue("Hero");
    expect(screen.getByRole("button", { name: "Embark on Adventure" })).toBeEnabled();
  });

  it("starts the game with the prefilled name", () => {
    const game = renderScreen();

    fireEvent.click(screen.getByRole("button", { name: "Embark on Adventure" }));

    expect(game.startGame).toHaveBeenCalledWith({ mode: "fantasy", heroName: "Hero" });
  });

  it("still requires a name when the field is cleared", () => {
    renderScreen();

    fireEvent.change(screen.getByLabelText("Hero Name"), { target: { value: "   " } });

    expect(screen.getByRole("button", { name: "Embark on Adventure" })).toBeDisabled();
  });
});
