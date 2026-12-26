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

const renderScreen = (overrides: Partial<GameContextType> = {}) => {
  const game = {
    gameState: null,
    gameMode: "fantasy",
    currentScreen: "setup",
    rateLimitedUntil: null,
    quotaNotice: null,
    byok: null,
    byokRemembered: false,
    isWaiting: false,
    setGameMode: vi.fn(),
    setCurrentScreen: vi.fn(),
    startGame: vi.fn(),
    setByok: vi.fn(),
    setByokRemembered: vi.fn(),
    forgetByok: vi.fn(),
    ...overrides,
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
      configured: true,
      capped: true,
      byok: { required: false, accepted: true },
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
      configured: true,
      capped: true,
      byok: { required: false, accepted: true },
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
      },
    });

    renderScreen();

    expect(await screen.findByLabelText("OpenAI key")).toBeInTheDocument();
  });

  it("explains quota exhaustion and opens the personal-key form", async () => {
    renderScreen({
      quotaNotice: {
        scope: "daily-ip",
        message: "Your daily model-call budget has been exhausted. Try again tomorrow.",
        recoverable: true,
      },
    });

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Use your own key to keep playing."
    );
    expect(screen.getByLabelText("OpenAI key")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /limit reached/i })
    ).toBeDisabled();
  });

  it("offers the rules reference from setup", () => {
    renderScreen();

    fireEvent.click(screen.getByRole("button", { name: "How checks work" }));

    expect(screen.getByRole("alertdialog")).toHaveTextContent("Checks");
  });

  it("prefills a default name so a player can embark immediately", () => {
    renderScreen();

    expect(screen.getByLabelText("Hero Name")).toHaveValue("Hero");
    expect(screen.getByRole("button", { name: "Embark on Adventure" })).toBeEnabled();
  });

  it("starts the game with the prefilled name and default boundaries", () => {
    const game = renderScreen();

    fireEvent.click(screen.getByRole("button", { name: "Embark on Adventure" }));

    expect(game.startGame).toHaveBeenCalledWith({
      mode: "fantasy",
      heroName: "Hero",
      boundaries: { tone: "standard", optOuts: [], custom: "" },
    });
  });

  it("keeps content boundary fields behind a settings dialog", () => {
    const game = renderScreen();

    expect(screen.queryByLabelText("Tone")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Boundary note (optional)")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Content settings" }));
    const dialog = screen.getByRole("alertdialog", { name: "Content settings" });
    expect(dialog).toBeVisible();
    fireEvent.change(screen.getByLabelText("Tone"), { target: { value: "family-friendly" } });
    fireEvent.click(screen.getByLabelText("Horror"));
    fireEvent.click(screen.getByLabelText("Romance"));
    fireEvent.change(screen.getByLabelText("Boundary note (optional)"), {
      target: { value: "  no spiders  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Embark on Adventure" }));

    expect(game.startGame).toHaveBeenCalledWith({
      mode: "fantasy",
      heroName: "Hero",
      boundaries: {
        tone: "family-friendly",
        optOuts: ["horror", "romance"],
        custom: "no spiders",
      },
    });
  });

  it("still requires a name when the field is cleared", () => {
    renderScreen();

    fireEvent.change(screen.getByLabelText("Hero Name"), { target: { value: "   " } });

    expect(screen.getByRole("button", { name: "Embark on Adventure" })).toBeDisabled();
  });
});
