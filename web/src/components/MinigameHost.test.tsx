import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MinigameHost, MINIGAME_START_DELAY_MS } from "./MinigameHost";

const context = vi.hoisted(() => ({
  game: null as unknown as Record<string, unknown>,
}));

vi.mock("../contexts/GameContext", () => ({
  useGame: () => context.game,
}));

const setWaiting = (isWaiting: boolean) => {
  context.game = {
    gameMode: "fantasy",
    isWaiting,
    collectMinigameCoins: vi.fn(),
  };
};

const renderHost = () => render(<MinigameHost />);

describe("MinigameHost", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0.5);
    setWaiting(true);
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
    context.game = null;
  });

  it("stays hidden while the request is fast", () => {
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS - 1);
    });

    expect(screen.queryByTestId("minigame-host")).toBeNull();
  });

  it("shows a game once the request is slow", () => {
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });

    expect(screen.getByTestId("minigame-host")).toBeInTheDocument();
    expect(screen.getByLabelText("Falling Coins minigame")).toBeInTheDocument();
  });

  it("never shows a game when nothing is in flight", () => {
    setWaiting(false);
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS * 2);
    });

    expect(screen.queryByTestId("minigame-host")).toBeNull();
  });

  it("hides the game when the wait ends", () => {
    const { rerender } = renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });
    expect(screen.getByTestId("minigame-host")).toBeInTheDocument();

    setWaiting(false);
    rerender(<MinigameHost />);

    expect(screen.queryByTestId("minigame-host")).toBeNull();
  });

  it("closes itself after the game's duration", () => {
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });
    expect(screen.getByTestId("minigame-host")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(5_000);
    });

    expect(screen.queryByTestId("minigame-host")).toBeNull();
  });

  it("stays closed for the rest of the wait after Skip", () => {
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });

    fireEvent.click(screen.getByRole("button", { name: "Skip" }));

    expect(screen.queryByTestId("minigame-host")).toBeNull();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS * 2);
    });

    expect(screen.queryByTestId("minigame-host")).toBeNull();
  });

  it("offers a new game on the next wait", () => {
    const { rerender } = renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });
    fireEvent.click(screen.getByRole("button", { name: "Skip" }));

    setWaiting(false);
    rerender(<MinigameHost />);

    setWaiting(true);
    rerender(<MinigameHost />);

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });

    expect(screen.getByTestId("minigame-host")).toBeInTheDocument();
  });

  it("banks collected coins through the game context", () => {
    const collectMinigameCoins = vi.fn();
    context.game = { gameMode: "fantasy", isWaiting: true, collectMinigameCoins };
    renderHost();

    act(() => {
      vi.advanceTimersByTime(MINIGAME_START_DELAY_MS);
    });
    fireEvent.click(screen.getByTestId("falling-coin"));

    expect(collectMinigameCoins).toHaveBeenCalledWith(1);
  });
});
