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
  purchaseItem: vi.fn(),
  rerollCheck: vi.fn(),
  selectCharacter: vi.fn(),
  useItem: vi.fn(),
}));

vi.mock("../utils/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../utils/api")>();
  return { ...actual, gameApi: api };
});
vi.mock("@/hooks/use-toast", () => ({ toast: vi.fn() }));

const UUID = "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";
const GAME_ID_STORAGE_KEY = "inkdeep.gameId";
const RECENT_RUNS_KEY = "inkdeep.recentRuns";

const state = (overrides: Partial<GameState> = {}): GameState => ({
  uuid: UUID,
  mode: "fantasy",
  heroName: "Mira",
  scenarioDescription: "A monastery above the clouds.",
  characterDescription: "A patient archivist.",
  items: [],
  maxRerolls: 3,
  currentRerolls: 3,
  canReroll: false,
  characterOptionSetId: "characters",
  currentFloor: 2,
  maxFloors: 10,
  adventureText: "A rusted bridge groans above a bottomless chasm.",
  options: ["Cross carefully"],
  isGameComplete: false,
  coins: 0,
  ...overrides,
});

const wrapper = ({ children }: { children: ReactNode }) => <GameProvider>{children}</GameProvider>;

/** Render the provider with a resumable game, so actions have a uuid. */
async function renderGame() {
  const view = renderHook(() => useGame(), { wrapper });
  await waitFor(() => expect(view.result.current.gameState?.uuid).toBe(UUID));
  return view;
}

beforeEach(() => {
  window.sessionStorage.clear();
  window.localStorage.clear();
  window.sessionStorage.setItem(GAME_ID_STORAGE_KEY, UUID);
  api.createGame.mockReset();
  api.getGame.mockReset();
  api.makeChoice.mockReset();
  api.purchaseItem.mockReset();
  api.rerollCheck.mockReset();
  api.selectCharacter.mockReset();
  api.useItem.mockReset();
  api.getGame.mockResolvedValue(state());
  vi.mocked(toast).mockClear();
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  window.sessionStorage.clear();
  window.localStorage.clear();
  vi.restoreAllMocks();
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
    expect(api.purchaseItem).toHaveBeenCalledWith(UUID, "silver-lockpick", null);
    expect(result.current.gameState?.coins).toBe(5);
    expect(result.current.gameState?.items).toHaveLength(1);
    expect(result.current.gameState?.shop?.[0].owned).toBe(true);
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

describe("GameContext item use", () => {
  it("uses an item and applies the healed state", async () => {
    api.getGame.mockResolvedValue(
      state({
        health: 3,
        maxHealth: 6,
        items: [
          {
            id: "draught-1",
            name: "Healing Draught",
            description: "A bitter tonic.",
            rarity: "common",
            kind: "treasure",
            usable: true,
            effect: { kind: "heal", amount: 2 },
          },
        ],
      }),
    );
    api.useItem.mockResolvedValue(state({ health: 5, maxHealth: 6, items: [] }));
    const { result } = await renderGame();

    let used!: boolean;
    await act(async () => {
      used = await result.current.useItem("draught-1");
    });

    expect(used).toBe(true);
    expect(api.useItem).toHaveBeenCalledWith(UUID, "draught-1", null);
    expect(result.current.gameState?.health).toBe(5);
    expect(result.current.gameState?.items).toEqual([]);
    expect(toast).toHaveBeenCalledWith(
      expect.objectContaining({ description: "Healing Draught restored 2 health." }),
    );
  });

  it("reports a rejected item use without changing the state", async () => {
    api.useItem.mockRejectedValue(new Error("Your health is already full"));
    const { result } = await renderGame();

    let used!: boolean;
    await act(async () => {
      used = await result.current.useItem("draught-1");
    });

    expect(used).toBe(false);
    expect(console.error).toHaveBeenCalled();
  });
});

describe("GameContext recent runs", () => {
  const recent = (overrides: Partial<Record<string, unknown>> = {}) => ({
    uuid: UUID,
    heroName: "Mira",
    mode: "fantasy",
    currentFloor: 2,
    maxFloors: 10,
    updatedAt: 100,
    ...overrides,
  });

  it("continues a recent run through GET and routes to its screen", async () => {
    window.localStorage.setItem(RECENT_RUNS_KEY, JSON.stringify([recent()]));
    api.getGame.mockResolvedValue(
      state({ characterDescription: "A patient archivist.", currentFloor: 3 }),
    );
    const { result } = await renderGame();

    expect(result.current.recentRuns).toHaveLength(1);
    let continued!: boolean;
    await act(async () => {
      continued = await result.current.continueRun(UUID);
    });

    expect(continued).toBe(true);
    expect(api.getGame).toHaveBeenCalledWith(UUID, 5_000, null);
    expect(result.current.currentScreen).toBe("adventure");
    expect(result.current.gameState?.currentFloor).toBe(3);
    expect(JSON.parse(window.localStorage.getItem(RECENT_RUNS_KEY) ?? "[]")[0]).toMatchObject({
      uuid: UUID,
      currentFloor: 3,
    });
  });

  it("removes a missing recent run and explains it is gone", async () => {
    window.localStorage.setItem(RECENT_RUNS_KEY, JSON.stringify([recent()]));
    window.sessionStorage.removeItem(GAME_ID_STORAGE_KEY);
    api.getGame.mockRejectedValue(Object.assign(new Error("missing"), { status: 404 }));
    const { result } = renderHook(() => useGame(), { wrapper });

    let continued!: boolean;
    await act(async () => {
      continued = await result.current.continueRun(UUID);
    });

    expect(continued).toBe(false);
    expect(result.current.currentScreen).toBe("landing");
    expect(result.current.recentRuns).toEqual([]);
    expect(window.localStorage.getItem(RECENT_RUNS_KEY)).toBe("[]");
    expect(toast).toHaveBeenCalledWith(
      expect.objectContaining({ title: "Saved adventure not found" }),
    );
  });

  it("keeps a recent run on a network failure so the player can retry", async () => {
    window.localStorage.setItem(RECENT_RUNS_KEY, JSON.stringify([recent()]));
    window.sessionStorage.removeItem(GAME_ID_STORAGE_KEY);
    api.getGame.mockRejectedValue(new Error("Offline"));
    const { result } = renderHook(() => useGame(), { wrapper });

    await act(async () => {
      await result.current.continueRun(UUID);
    });

    expect(result.current.currentScreen).toBe("landing");
    expect(result.current.recentRuns).toHaveLength(1);
    expect(toast).toHaveBeenCalledWith(
      expect.objectContaining({ title: "Could not resume adventure" }),
    );
  });

  it("forgets a local run without touching the server", async () => {
    window.localStorage.setItem(RECENT_RUNS_KEY, JSON.stringify([recent()]));
    const { result } = await renderGame();
    api.getGame.mockClear();

    act(() => result.current.forgetRun(UUID));

    expect(result.current.recentRuns).toEqual([]);
    expect(JSON.parse(window.localStorage.getItem(RECENT_RUNS_KEY) ?? "[]")).toEqual([]);
    expect(api.getGame).not.toHaveBeenCalled();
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

  it("keeps the adventure screen when a fatal check can be rerolled", async () => {
    api.makeChoice.mockResolvedValue(
      state({ health: 0, maxHealth: 6, isGameOver: true, canReroll: true }),
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.currentScreen).toBe("adventure");
  });

  it("returns to the defeat screen when a reroll also fails the run", async () => {
    api.getGame.mockResolvedValue(
      state({ health: 0, maxHealth: 6, isGameOver: true, canReroll: true }),
    );
    api.rerollCheck.mockResolvedValue(
      state({ health: 0, maxHealth: 6, isGameOver: true, canReroll: false, currentRerolls: 1 }),
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.rerollCheck();
    });

    expect(result.current.currentScreen).toBe("defeat");
  });
});

describe("GameContext rerolls", () => {
  it("rerolls the failed check and applies the new state", async () => {
    api.getGame.mockResolvedValue(
      state({ health: 1, maxHealth: 6, canReroll: true, currentRerolls: 0 }),
    );
    api.rerollCheck.mockResolvedValue(
      state({ health: 1, maxHealth: 6, canReroll: false, currentRerolls: 1 }),
    );
    const { result } = await renderGame();

    let succeeded!: boolean;
    await act(async () => {
      succeeded = await result.current.rerollCheck();
    });

    expect(succeeded).toBe(true);
    expect(api.rerollCheck).toHaveBeenCalledWith(UUID, null);
    expect(result.current.gameState?.currentRerolls).toBe(1);
    expect(result.current.gameState?.canReroll).toBe(false);
  });

  it("does nothing when the server has not offered a reroll", async () => {
    const { result } = await renderGame();

    let succeeded!: boolean;
    await act(async () => {
      succeeded = await result.current.rerollCheck();
    });

    expect(succeeded).toBe(false);
    expect(api.rerollCheck).not.toHaveBeenCalled();
  });
});

describe("GameContext choices", () => {
  it("passes a readied Flourish to the API", async () => {
    api.makeChoice.mockResolvedValue(state());
    const { result } = await renderGame();

    let succeeded!: boolean;
    await act(async () => {
      succeeded = await result.current.makeChoice("Cross carefully", true);
    });

    expect(succeeded).toBe(true);
    expect(api.makeChoice).toHaveBeenCalledWith(UUID, "Cross carefully", true, null);
  });
});

describe("GameContext setup errors", () => {
  const SERVER_DETAIL =
    "Could not generate the first encounter: OpenAI request failed with status 401. " +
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

  it("shows the server message when a check reroll fails", async () => {
    api.getGame.mockResolvedValue(
      state({ canReroll: true, currentRerolls: 2 })
    );
    api.rerollCheck.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.rerollCheck();
    });

    expect(lastToast()).toMatchObject({
      title: "Could Not Reroll",
      description: SERVER_DETAIL,
      variant: "destructive",
    });
  });

  it("shows the server message when selecting a hero fails", async () => {
    api.getGame.mockResolvedValue(
      state({ characterDescription: "", characters: ["A patient archivist."] })
    );
    api.selectCharacter.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.selectCharacter(0);
    });

    expect(lastToast()).toMatchObject({
      title: "Could Not Select",
      description: SERVER_DETAIL,
      variant: "destructive",
    });
  });

  it("does not repeat the error toast when the game is gone", async () => {
    api.getGame.mockResolvedValue(
      state({ canReroll: true, currentRerolls: 2 })
    );
    api.rerollCheck.mockRejectedValue(new ApiError(SERVER_DETAIL, 502));
    const { result } = await renderGame();

    // The reload behind the failed reroll finds that the game no longer exists.
    api.getGame.mockRejectedValue(new ApiError("Game not found", 404));

    await act(async () => {
      await result.current.rerollCheck();
    });

    // recoverGame reports the missing game once; the reroll adds no second toast.
    expect(lastToast()).toMatchObject({ title: "Saved adventure not found" });
    expect(result.current.currentScreen).toBe("landing");
  });
});

describe("GameContext rate limit scopes", () => {
  const lastToast = () => vi.mocked(toast).mock.calls.at(-1)?.[0];
  const DAILY_DETAIL =
    "Your daily model-call budget has been exhausted. Try again tomorrow.";

  it("keeps a short burst limit as a timed cooldown", async () => {
    api.makeChoice.mockRejectedValue(
      new ApiError("Too many model requests. Wait a moment and try again.", 429, 30, "minute")
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.rateLimitedUntil).toBeGreaterThan(Date.now());
    expect(result.current.quotaNotice).toBeNull();
    expect(lastToast()).toMatchObject({
      title: "Slow Down",
      variant: "destructive",
    });
  });

  it("honors a transient provider rate limit instead of claiming quota", async () => {
    const detail =
      "The shared demo key is temporarily rate limited. Try again shortly.";
    api.makeChoice.mockRejectedValue(new ApiError(detail, 429, 7, "provider"));
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.rateLimitedUntil).toBeGreaterThan(Date.now());
    expect(result.current.quotaNotice).toBeNull();
    expect(lastToast()).toMatchObject({
      title: "Rate Limited",
      description: detail,
      variant: "destructive",
    });

    let retried!: boolean;
    await act(async () => {
      retried = await result.current.makeChoice("Cross carefully");
    });
    expect(retried).toBe(false);
    expect(api.makeChoice).toHaveBeenCalledTimes(1);
  });

  it("keeps genuine provider quota exhaustion recoverable with a key", async () => {
    const detail =
      "The shared demo key has reached its provider quota. Try again later, or use your own key.";
    api.makeChoice.mockRejectedValue(
      new ApiError(detail, 429, 3_600, "provider-quota")
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.rateLimitedUntil).toBeNull();
    expect(result.current.quotaNotice).toEqual({
      scope: "provider-quota",
      message: detail,
      recoverable: true,
    });
    expect(lastToast()).toMatchObject({ title: "Demo Limit Reached" });
  });

  it("blocks actions while a quota notice is active", async () => {
    api.makeChoice.mockRejectedValueOnce(
      new ApiError(DAILY_DETAIL, 429, 36_000, "daily-ip")
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });
    await act(async () => {
      expect(await result.current.makeChoice("Cross carefully")).toBe(false);
    });
    expect(api.makeChoice).toHaveBeenCalledTimes(1);

    api.makeChoice.mockResolvedValue(state());
    await act(async () => {
      result.current.setByok({
        provider: "groq",
        supplied: "synthetic-value",
        model: "",
      });
    });
    await act(async () => {
      expect(await result.current.makeChoice("Cross carefully")).toBe(true);
    });
    expect(api.makeChoice).toHaveBeenCalledTimes(2);
  });

  it("shows quota exhaustion without a countdown lockout", async () => {
    api.makeChoice.mockRejectedValue(
      new ApiError(DAILY_DETAIL, 429, 36_000, "daily-ip")
    );
    const { result } = await renderGame();

    let succeeded!: boolean;
    await act(async () => {
      succeeded = await result.current.makeChoice("Cross carefully");
    });

    expect(succeeded).toBe(false);
    expect(result.current.rateLimitedUntil).toBeNull();
    expect(result.current.quotaNotice).toEqual({
      scope: "daily-ip",
      message: DAILY_DETAIL,
      recoverable: true,
    });
    expect(result.current.currentScreen).toBe("adventure");
    expect(lastToast()).toMatchObject({
      title: "Demo Limit Reached",
      description: DAILY_DETAIL,
    });
    expect(lastToast()).not.toMatchObject({ variant: "destructive" });
  });

  it("clears the quota notice once a personal key is supplied", async () => {
    api.makeChoice.mockRejectedValue(
      new ApiError(DAILY_DETAIL, 429, 36_000, "daily")
    );
    const { result } = await renderGame();

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });
    expect(result.current.quotaNotice).not.toBeNull();

    await act(async () => {
      result.current.setByok({
        provider: "groq",
        supplied: "synthetic-value",
        model: "",
      });
    });

    expect(result.current.quotaNotice).toBeNull();
    expect(result.current.currentScreen).toBe("adventure");
  });

  it("does not promise BYOK recovery for own-key or per-game limits", async () => {
    api.makeChoice.mockRejectedValue(
      new ApiError(
        "Your daily request budget for your own key has been exhausted. Try again tomorrow.",
        429,
        36_000,
        "daily-ip-byok"
      )
    );
    const { result } = await renderGame();
    await act(async () => {
      result.current.setByok({
        provider: "groq",
        supplied: "synthetic-value",
        model: "",
      });
    });

    await act(async () => {
      await result.current.makeChoice("Cross carefully");
    });

    expect(result.current.rateLimitedUntil).toBeNull();
    expect(result.current.quotaNotice?.recoverable).toBe(false);
    expect(lastToast()).toMatchObject({ title: "Key Limit Reached" });
  });
});

describe("GameContext bring-your-own-key", () => {
  const credential = {
    provider: "groq" as const,
    supplied: "synthetic-value",
    model: "",
  };

  it("keeps the key in memory unless the player opts into session storage", async () => {
    const { result } = await renderGame();

    await act(async () => {
      result.current.setByok(credential);
    });

    expect(result.current.byok).toEqual(credential);
    expect(window.sessionStorage.getItem("inkdeep.byok")).toBeNull();
    expect(window.localStorage.getItem("inkdeep.byok")).toBeNull();
  });

  it("writes to session storage only after opting in", async () => {
    const { result } = await renderGame();

    await act(async () => {
      result.current.setByok(credential);
      result.current.setByokRemembered(true);
    });

    expect(JSON.parse(window.sessionStorage.getItem("inkdeep.byok") ?? "")).toEqual(
      credential
    );
    expect(window.localStorage.getItem("inkdeep.byok")).toBeNull();

    await act(async () => {
      result.current.setByok({ ...credential, model: "gpt-4o" });
    });
    expect(
      JSON.parse(window.sessionStorage.getItem("inkdeep.byok") ?? "").model
    ).toBe("gpt-4o");
  });

  it("restores a remembered key on mount", async () => {
    window.sessionStorage.setItem("inkdeep.byok", JSON.stringify(credential));

    const { result } = await renderGame();

    expect(result.current.byok).toEqual(credential);
    expect(result.current.byokRemembered).toBe(true);
  });

  it("forget clears both the in-memory key and session storage", async () => {
    window.sessionStorage.setItem("inkdeep.byok", JSON.stringify(credential));
    const { result } = await renderGame();

    await act(async () => {
      result.current.forgetByok();
    });

    expect(result.current.byok).toBeNull();
    expect(result.current.byokRemembered).toBe(false);
    expect(window.sessionStorage.getItem("inkdeep.byok")).toBeNull();
  });

  it("forwards the key with game requests", async () => {
    const { result } = await renderGame();
    await act(async () => {
      result.current.setByok(credential);
    });

    await act(async () => {
      await result.current.purchaseItem("silver-lockpick");
    });

    expect(api.purchaseItem).toHaveBeenCalledWith(UUID, "silver-lockpick", credential);
  });
});
