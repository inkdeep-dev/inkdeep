import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { COIN_FALL_MS, COIN_SPAWN_MS, FallingCoins } from "./FallingCoins";

const activeLane = (container: HTMLElement) => {
  const lanes = Array.from(container.querySelectorAll('[data-lane]'));
  return lanes.findIndex((lane) => lane.getAttribute('data-active') === 'true');
};

describe("FallingCoins", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // Deterministic lanes keep assertions about counts independent of position.
    vi.spyOn(Math, "random").mockReturnValue(0.5);
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("spawns a coin right away so the game never starts empty", () => {
    render(<FallingCoins onCoin={vi.fn()} />);

    expect(screen.getAllByTestId("falling-coin")).toHaveLength(1);
  });

  it("collects a coin when it is tapped", () => {
    const onCoin = vi.fn();
    render(<FallingCoins onCoin={onCoin} />);

    fireEvent.click(screen.getByTestId("falling-coin"));

    expect(onCoin).toHaveBeenCalledWith(1);
    expect(screen.queryByTestId("falling-coin")).toBeNull();
  });

  it("lets keyboard players scoop up the oldest coin with Space", () => {
    const onCoin = vi.fn();
    render(<FallingCoins onCoin={onCoin} />);

    act(() => {
      vi.advanceTimersByTime(COIN_SPAWN_MS);
    });
    expect(screen.getAllByTestId("falling-coin")).toHaveLength(2);

    fireEvent.keyDown(screen.getByTestId("falling-coins"), { key: " " });

    expect(onCoin).toHaveBeenCalledWith(1);
    expect(screen.getAllByTestId("falling-coin")).toHaveLength(1);
  });

  it("also accepts Enter as the scoop key", () => {
    const onCoin = vi.fn();
    render(<FallingCoins onCoin={onCoin} />);

    fireEvent.keyDown(screen.getByTestId("falling-coins"), { key: "Enter" });

    expect(onCoin).toHaveBeenCalledWith(1);
  });

  it("moves the basket with the arrow keys and stops at the edges", () => {
    const { container } = render(<FallingCoins onCoin={vi.fn()} />);
    const arena = screen.getByTestId("falling-coins");

    expect(activeLane(container)).toBe(1);

    fireEvent.keyDown(arena, { key: "ArrowLeft" });
    expect(activeLane(container)).toBe(0);

    fireEvent.keyDown(arena, { key: "ArrowLeft" });
    expect(activeLane(container)).toBe(0);

    fireEvent.keyDown(arena, { key: "ArrowRight" });
    fireEvent.keyDown(arena, { key: "ArrowRight" });
    expect(activeLane(container)).toBe(2);
  });

  it("drops uncollected coins without awarding them", () => {
    const onCoin = vi.fn();
    render(<FallingCoins onCoin={onCoin} />);

    act(() => {
      vi.advanceTimersByTime(COIN_FALL_MS);
    });

    expect(onCoin).not.toHaveBeenCalled();
    expect(screen.getAllByTestId("falling-coin")).toHaveLength(2);
  });

  it("stops spawning coins once unmounted", () => {
    const { unmount } = render(<FallingCoins onCoin={vi.fn()} />);

    unmount();

    expect(vi.getTimerCount()).toBe(0);
  });
});
