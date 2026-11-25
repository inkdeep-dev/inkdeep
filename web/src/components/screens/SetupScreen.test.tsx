import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SetupScreen } from "./SetupScreen";
import type { GameContextType } from "../../types/game";

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock("../../contexts/GameContext", () => ({
  useGame: () => context.game,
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
