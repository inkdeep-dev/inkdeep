import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GameProvider, useGame } from "./GameContext";
import type { GameState } from "../types/game";
import { ApiError } from "../utils/api";
import { toast } from "@/hooks/use-toast";

const api = vi.hoisted(() => ({
  createGame: vi.fn(),
  getGame: vi.fn(),
  makeChoice: vi.fn(),
  claimReward: vi.fn(),
  purchaseItem: vi.fn(),
  rerollScenarios: vi.fn(),
  selectScenario: vi.fn(),
}));

vi.mock("../utils/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../utils/api")>();
  return { ...actual, gameApi: api };
});
vi.mock("@/hooks/use-toast", () => ({ toast: vi.fn() }));

const UUID = "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";
const GAME_ID_STORAGE_KEY = "inkdeep.gameId";

const state = (overrides: Partial<GameState> = {}): GameState => ({
  uuid: UUID,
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
  options: ["Cross carefully"],
  isGameComplete: false,
  coins: 0,
  ...overrides,
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

const wrapper = ({ children }: { children: ReactNode }) => <GameProvider>{children}</GameProvider>;

/** Render the provider with a resumable game, so mid-game waits have a uuid. */
async function renderGame() {
  const view = renderHook(() => useGame(), { wrapper });
  await waitFor(() => expect(view.result.current.gameState?.uuid).toBe(UUID));
  return view;
}

beforeEach(() => {
  window.sessionStorage.clear();
  window.sessionStorage.setItem(GAME_ID_STORAGE_KEY, UUID);
  api.createGame.mockReset();
  api.getGame.mockReset();
  api.makeChoice.mockReset();
  api.claimReward.mockReset();
  api.purchaseItem.mockReset();
  api.rerollScenarios.mockReset();
  api.selectScenario.mockReset();
  api.getGame.mockResolvedValue(state());
  api.claimReward.mockResolvedValue(state({ coins: 0 }));
  vi.mocked(toast).mockClear();
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("GameContext wait minigame", () => {
  it("reports a wait while a request is in flight", async () => {
    const pending = deferred<GameState>();
    api.makeChoice.mockReturnValue(pending.promise);
    const { result } = await renderGame();

    let choice!: Promise<boolean>;
    act(() => {
      choice = result.current.makeChoice("Cross carefully");
    });
    expect(result.current.isWaiting).toBe(true);

    await act(async () => {
      pending.resolve(state());
      await choice;
    });

    expect(result.current.isWaiting).toBe(false);
  });

  it("does not run the minigame while creating a game", async () => {
    const pending = deferred<GameState>();
    api.createGame.mockReturnValue(pending.promise);
    const { result } = await renderGame();

    let started!: Promise<void>;
    act(() => {
      started = result.current.startGame({ mode: "fantasy", heroName: "Mira" });
    });

    expect(result.current.isWaiting).toBe(false);

    await act(async () => {
      pending.resolve(state({ coins: 0 }));
      await started;
    });

    expect(result.current.isWaiting).toBe(false);
    expect(api.claimReward).not.toHaveBeenCalled();
  });

  it("does not run the minigame while selecting a scenario", async () => {
    api.getGame.mockResolvedValue(state({ scenarios: ["A drowned city.", "A red moon.", "A fortress."] }));
    const pending = deferred<GameState>();
    api.selectScenario.mockReturnValue(pending.promise);
    const { result } = await renderGame();

    let selected!: Promise<void>;
    act(() => {
      selected = result.current.selectScenario(0);
    });

    expect(result.current.isWaiting).toBe(false);

    await act(async () => {
      pending.resolve(state({ characterDescription: "" }));
      await selected;
    });

    expect(result.current.isWaiting).toBe(false);
    expect(api.claimReward).not.toHaveBeenCalled();
  });

  it("banks the coins collected during the wait exactly once", async () => {
    const pending = deferred<GameState>();
    api.makeChoice.mockReturnValue(pending.promise);
    api.claimReward.mockResolvedValue(state({ coins: 3 }));
    const { result } = await renderGame();

    let choice!: Promise<boolean>;
    act(() => {
      choice = result.current.makeChoice("Cross carefully");
    });
    act(() => {
      result.current.collectMinigameCoins(1);
      result.current.collectMinigameCoins(2);
    });

    await act(async () => {
      pending.resolve(state());
      await choice;
    });

    await waitFor(() => expect(api.claimReward).toHaveBeenCalledTimes(1));
    const [uuid, token, coins] = api.claimReward.mock.calls[0];
    expect(uuid).toBe(UUID);
    expect(typeof token).toBe("string");
    expect(token.length).toBeGreaterThan(0);
    expect(coins).toBe(3);

    await waitFor(() => expect(result.current.gameState?.coins).toBe(3));
  });

  it("does not call the reward endpoint when nothing was collected", async () => {
    api.makeChoice.mockResolvedValue(state({ coins: 4 }));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(api.claimReward).not.toHaveBeenCalled();
    expect(result.current.gameState?.coins).toBe(4);
  });

  it("still banks coins when the request fails", async () => {
    const pending = deferred<GameState>();
    api.makeChoice.mockReturnValue(pending.promise);
    api.claimReward.mockResolvedValue(state({ coins: 2 }));
    const { result } = await renderGame();

    let choice!: Promise<boolean>;
    act(() => {
      choice = result.current.makeChoice("Cross carefully");
    });
    act(() => {
      result.current.collectMinigameCoins(2);
    });

    await act(async () => {
      pending.reject(new Error("model unavailable"));
      await choice;
    });

    expect(result.current.isWaiting).toBe(false);
    await waitFor(() => expect(api.claimReward).toHaveBeenCalledWith(UUID, expect.any(String), 2));
  });

  it("ignores coins collected while no request is in flight", async () => {
    api.makeChoice.mockResolvedValue(state());
    const { result } = await renderGame();

    act(() => {
      result.current.collectMinigameCoins(5);
    });
    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(api.claimReward).not.toHaveBeenCalled();
  });

  it("keeps a newer balance from the game over the claimed one", async () => {
    const choicePending = deferred<GameState>();
    const claimPending = deferred<GameState>();
    api.makeChoice.mockReturnValue(choicePending.promise);
    api.claimReward.mockReturnValue(claimPending.promise);
    const { result } = await renderGame();

    let choice!: Promise<boolean>;
    act(() => {
      choice = result.current.makeChoice("Cross carefully");
    });
    act(() => {
      result.current.collectMinigameCoins(1);
    });

    await act(async () => {
      choicePending.resolve(state({ coins: 9 }));
      await choice;
    });

    await waitFor(() => expect(api.claimReward).toHaveBeenCalledTimes(1));

    await act(async () => {
      claimPending.resolve(state({ coins: 1 }));
    });

    expect(result.current.gameState?.coins).toBe(9);
  });

  it("keeps playing when the reward claim fails", async () => {
    const pending = deferred<GameState>();
    api.makeChoice.mockReturnValue(pending.promise);
    api.claimReward.mockRejectedValue(new Error("rate limited"));
    const { result } = await renderGame();

    let choice!: Promise<boolean>;
    act(() => {
      choice = result.current.makeChoice("Cross carefully");
    });
    act(() => {
      result.current.collectMinigameCoins(1);
    });

    await act(async () => {
      pending.resolve(state());
      await choice;
    });

    await waitFor(() => expect(api.claimReward).toHaveBeenCalledTimes(1));
    expect(result.current.isWaiting).toBe(false);
    expect(result.current.gameState?.coins).toBe(0);
  });
});

describe("GameContext shop", () => {
  const catalog = [
    {
      id: "silver-lockpick",
      name: "Silver Lockpick",
      description: "A slim pick.",
      rarity: "uncommon" as const,
      kind: "tool" as const,
      price: 20,
      unique: true,
      owned: false,
    },
  ];

  it("buys an item and applies the returned state without a wait", async () => {
    api.purchaseItem.mockResolvedValue(
      state({
        coins: 5,
        items: [
          {
            id: "item-1",
            name: "Silver Lockpick",
            description: "A slim pick.",
            rarity: "uncommon",
            kind: "tool",
          },
        ],
        shop: [{ ...catalog[0], owned: true }],
      }),
    );
    const { result } = await renderGame();

    let bought!: boolean;
    await act(async () => {
      bought = await result.current.purchaseItem("silver-lockpick");
    });

    expect(bought).toBe(true);
    expect(api.purchaseItem).toHaveBeenCalledWith(UUID, "silver-lockpick");
    expect(result.current.gameState?.coins).toBe(5);
    expect(result.current.gameState?.items).toHaveLength(1);
    expect(result.current.gameState?.shop?.[0].owned).toBe(true);
    expect(result.current.isWaiting).toBe(false);
  });

  it("reports a rejected purchase without changing the state", async () => {
    api.purchaseItem.mockRejectedValue(new Error("Not enough coins"));
    api.getGame.mockResolvedValue(state({ coins: 3, shop: catalog }));
    const { result } = await renderGame();

    let bought!: boolean;
    await act(async () => {
      bought = await result.current.purchaseItem("silver-lockpick");
    });

    expect(bought).toBe(false);
    expect(result.current.gameState?.coins).toBe(3);
    expect(result.current.gameState?.shop?.[0].owned).toBe(false);
    expect(console.error).toHaveBeenCalled();
  });
});

describe("GameContext defeat", () => {
  it("shows the defeat screen after a fatal outcome", async () => {
    api.makeChoice.mockResolvedValue(
      state({ health: 0, maxHealth: 6, isGameOver: true, options: [] }),
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.currentScreen).toBe("defeat");
    expect(result.current.gameState?.isGameOver).toBe(true);
    expect(result.current.gameState?.health).toBe(0);
  });

  it("restores the defeat screen when reloading a finished run", async () => {
    api.getGame.mockResolvedValue(state({ health: 0, maxHealth: 6, isGameOver: true }));

    const { result } = await renderGame();

    expect(result.current.currentScreen).toBe("defeat");
  });

  it("keeps the adventure screen while the hero is alive", async () => {
    api.makeChoice.mockResolvedValue(state({ health: 4, maxHealth: 6, isGameOver: false }));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.currentScreen).toBe("adventure");
  });
});

describe("GameContext setup errors", () => {
  const SERVER_DETAIL =
    "Could not generate scenario options: OpenAI request failed with status 401. " +
    "Check the model settings in api/.env: set OPENAI_API_KEY (and OPENAI_BASE_URL) " +
    "or GOOGLE_API_KEY, or set INK_DEEP_MODEL=fake to play without a provider.";

  const lastToast = () => vi.mocked(toast).mock.calls.at(-1)?.[0];

  it("shows the server message when creating a game fails", async () => {
    api.createGame.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.startGame({ mode: "fantasy", heroName: "Mira" });
    });

    expect(lastToast()).toMatchObject({
      title: "Error",
      description: SERVER_DETAIL,
      variant: "destructive",
    });
    expect(result.current.currentScreen).toBe("setup");
  });

  it("falls back to a generic message for network errors", async () => {
    api.createGame.mockRejectedValue(new TypeError("Failed to fetch"));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.startGame({ mode: "fantasy", heroName: "Mira" });
    });

    expect(lastToast()).toMatchObject({
      title: "Error",
      description: "Failed to create adventure. Please try again.",
    });
  });

  it("shows the server message when a scenario reroll fails", async () => {
    api.getGame.mockResolvedValue(
      state({ scenarios: ["A drowned city.", "A red moon.", "A fortress."], currentRerolls: 2 })
    );
    api.rerollScenarios.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.rerollScenarios();
    });

    expect(lastToast()).toMatchObject({
      title: "Could Not Reroll",
      description: SERVER_DETAIL,
      variant: "destructive",
    });
  });

  it("shows the server message when selecting a scenario fails", async () => {    api.getGame.mockResolvedValue(
      state({ scenarios: ["A drowned city.", "A red moon.", "A fortress."] })
    );
    api.selectScenario.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.selectScenario(0);
    });

    expect(lastToast()).toMatchObject({
      title: "Could Not Select",
      description: SERVER_DETAIL,
      variant: "destructive",
    });
  });

  it("does not repeat the error toast when the game is gone", async () => {
    api.getGame.mockResolvedValue(
      state({ scenarios: ["A drowned city.", "A red moon.", "A fortress."], currentRerolls: 2 })
    );
    api.rerollScenarios.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    // The reload behind the failed reroll finds that the game no longer exists.
    api.getGame.mockRejectedValue(new ApiError("Game not found", 404));

    await act(async () => {
      await result.current.rerollScenarios();
    });

    // recoverGame reports the missing game once; the reroll adds no second toast.
    expect(lastToast()).toMatchObject({ title: "Saved adventure not found" });
    expect(result.current.currentScreen).toBe("landing");
  });
});
