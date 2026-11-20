
import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from 'react';
import { GameContextType, GameMode, GameOptions, GameState } from '../types/game';
import { ApiError, gameApi } from '../utils/api';
import { toast } from '@/hooks/use-toast';

const GAME_ID_STORAGE_KEY = 'inkdeep.gameId';
const GAME_ID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const GameContext = createContext<GameContextType | undefined>(undefined);

function getSessionStorage(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.sessionStorage;
  } catch {
    // Browsers can deny storage access in private or restricted contexts.
    return null;
  }
}

function readStoredGameId(): string | null {
  try {
    return getSessionStorage()?.getItem(GAME_ID_STORAGE_KEY) ?? null;
  } catch {
    return null;
  }
}

function saveGameId(uuid: string) {
  try {
    getSessionStorage()?.setItem(GAME_ID_STORAGE_KEY, uuid);
  } catch {
    // Restoring is best-effort when storage is unavailable.
  }
}

function clearStoredGameId() {
  try {
    getSessionStorage()?.removeItem(GAME_ID_STORAGE_KEY);
  } catch {
    // Restoring is best-effort when storage is unavailable.
  }
}

function isGameId(value: string): boolean {
  return GAME_ID_PATTERN.test(value);
}

function newWaitToken(): string {
  const cryptoApi = typeof crypto !== 'undefined' ? crypto : undefined;
  if (cryptoApi && typeof cryptoApi.randomUUID === 'function') {
    return cryptoApi.randomUUID();
  }
  return `wait-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function screenForGameState(game: GameState): GameContextType['currentScreen'] {
  if (game.isGameOver) {
    return 'defeat';
  }
  if (game.isGameComplete || game.characterDescription) {
    return 'adventure';
  }
  if (game.scenarioDescription) {
    return 'character';
  }
  return 'scenario';
}

function isNotFound(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'status' in error &&
    error.status === 404
  );
}

/**
 * Prefer the server's message: `ApiError.message` comes from the response
 * `detail`, which often explains how to fix the problem. Network failures keep
 * the caller's generic copy instead of surfacing "Failed to fetch".
 */
function errorDescription(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message.trim()) {
    return error.message;
  }
  return fallback;
}

const isRateLimitError = (error: unknown): error is { status: number; retryAfter?: unknown; message?: string } =>
  typeof error === 'object' && error !== null && (error as { status?: unknown }).status === 429;

const retryAfterSeconds = (error: unknown): number => {
  if (typeof error === 'object' && error !== null) {
    const retryAfter = (error as { retryAfter?: unknown }).retryAfter;
    if (typeof retryAfter === 'number' && Number.isFinite(retryAfter) && retryAfter >= 0) {
      return retryAfter;
    }
  }
  return 60;
};

export const useGame = () => {
  const context = useContext(GameContext);
  if (!context) {
    throw new Error('useGame must be used within a GameProvider');
  }
  return context;
};

export const GameProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [gameState, setGameState] = useState<GameState | null>(null);
  const [gameMode, setGameMode] = useState<GameMode>('fantasy');
  const [currentScreen, setCurrentScreen] = useState<GameContextType['currentScreen']>('landing');
  const [rateLimitedUntil, setRateLimitedUntil] = useState<number | null>(null);
  const [isWaiting, setIsWaiting] = useState(false);

  // Mirrors gameState so the reward claim after a request reads the freshest
  // game id instead of waiting for a re-render.
  const gameStateRef = useRef<GameState | null>(null);
  const pendingWaits = useRef(0);
  const waitToken = useRef<string | null>(null);
  const earnedCoins = useRef(0);
  // A response can be generated before a reward claim lands, so its balance may
  // be lower than what the player has already won. `coinFloor` holds the balance
  // a claim reported until the next response has had a chance to include it.
  const coinFloor = useRef(0);

  const applyGameState = useCallback((next: GameState | null) => {
    if (!next) {
      coinFloor.current = 0;
      gameStateRef.current = null;
      setGameState(null);
      return;
    }

    const coins = Math.max(next.coins ?? 0, coinFloor.current);
    // Responses are authoritative once this one has carried the credit forward.
    coinFloor.current = 0;

    const merged: GameState = { ...next, coins };
    gameStateRef.current = merged;
    setGameState(merged);
  }, []);

  /** Show a banked balance without consuming the floor that a response may still need. */
  const showCoins = useCallback((uuid: string, coins: number) => {
    const current = gameStateRef.current;
    if (!current || current.uuid !== uuid) return;
    const merged: GameState = { ...current, coins: Math.max(current.coins ?? 0, coins) };
    gameStateRef.current = merged;
    setGameState(merged);
  }, []);

  const bankCoins = useCallback(
    (uuid: string, token: string, coins: number) => {
      void gameApi
        .claimReward(uuid, token, coins)
        .then((updated) => {
          const claimed = updated.coins ?? 0;
          coinFloor.current = Math.max(coinFloor.current, claimed);
          showCoins(updated.uuid, claimed);
        })
        .catch((claimError) => {
          // Coins are a bonus: a failed claim must not interrupt the game.
          console.error('Failed to bank minigame coins:', claimError);
        });
    },
    [showCoins]
  );

  const beginWait = useCallback(() => {
    if (pendingWaits.current === 0) {
      waitToken.current = newWaitToken();
      earnedCoins.current = 0;
      setIsWaiting(true);
    }
    pendingWaits.current += 1;
  }, []);

  const finishWait = useCallback(() => {
    pendingWaits.current = Math.max(0, pendingWaits.current - 1);
    if (pendingWaits.current > 0) return;

    setIsWaiting(false);
    const token = waitToken.current;
    const coins = earnedCoins.current;
    waitToken.current = null;
    earnedCoins.current = 0;

    const uuid = gameStateRef.current?.uuid;
    if (!token || coins <= 0 || !uuid) return;
    bankCoins(uuid, token, coins);
  }, [bankCoins]);

  /** Run an adventure action while the minigame host may show a game. */
  const withWait = useCallback(
    <T,>(run: () => Promise<T>): Promise<T> => {
      beginWait();
      return run().finally(finishWait);
    },
    [beginWait, finishWait]
  );

  const collectMinigameCoins = useCallback((count = 1) => {
    if (pendingWaits.current <= 0) return;
    earnedCoins.current += Math.max(0, Math.floor(count));
  }, []);

  const handleRateLimit = useCallback((error: unknown, fallback: GameContextType['currentScreen']) => {
    setRateLimitedUntil(Date.now() + retryAfterSeconds(error) * 1000);
    setCurrentScreen(fallback);
    toast({
      title: "Slow Down",
      description: error instanceof Error
        ? error.message
        : "Too many requests. Please wait and try again.",
      variant: "destructive"
    });
  }, []);

  const isRateLimitActive = useCallback(
    () => typeof rateLimitedUntil === 'number' && rateLimitedUntil > Date.now(),
    [rateLimitedUntil]
  );

  const gameGeneration = useRef(0);

  useEffect(() => {
    const generation = gameGeneration.current;
    const storedId = readStoredGameId();
    if (storedId === null) return;

    if (!isGameId(storedId)) {
      clearStoredGameId();
      setCurrentScreen('landing');
      toast({
        title: 'Saved adventure cleared',
        description: 'The saved game reference was invalid. Starting from the landing screen.'
      });
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const restoredState = await gameApi.getGame(storedId, 5_000);
        if (cancelled || generation !== gameGeneration.current) return;
        applyGameState(restoredState);
        setGameMode(restoredState.mode);
        setCurrentScreen(screenForGameState(restoredState));
        saveGameId(restoredState.uuid);
      } catch (restoreError) {
        if (cancelled || generation !== gameGeneration.current) return;
        console.error('Failed to restore saved game:', restoreError);
        const missing = isNotFound(restoreError);
        if (missing) clearStoredGameId();
        setCurrentScreen('landing');
        toast({
          title: missing ? 'Saved adventure not found' : 'Could not resume adventure',
          description: missing
            ? 'The previous game is no longer available. Starting from the landing screen.'
            : 'The game server could not be reached. You can try again from the landing screen.'
        });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [applyGameState]);

  /**
   * Reload the game after a failed action. `gone` means the game no longer
   * exists and the caller should not add a second explanation.
   */
  const recoverGame = useCallback(async (
    uuid: string,
    fallback: GameContextType['currentScreen'],
    generation: number
  ): Promise<'recovered' | 'gone' | 'failed'> => {
    if (generation !== gameGeneration.current) return 'failed';
    try {
      const updatedState = await gameApi.getGame(uuid, 5_000);
      if (generation !== gameGeneration.current) return 'failed';
      applyGameState(updatedState);
      setCurrentScreen(screenForGameState(updatedState));
      saveGameId(updatedState.uuid);
      return 'recovered';
    } catch (reloadError) {
      if (generation !== gameGeneration.current) return 'failed';
      console.error('Failed to reload game:', reloadError);
      if (isNotFound(reloadError)) {
        clearStoredGameId();
        setCurrentScreen('landing');
        toast({
          title: 'Saved adventure not found',
          description: 'The previous game is no longer available. Starting from the landing screen.'
        });
        return 'gone';
      }
      setCurrentScreen(fallback);
      return 'failed';
    }
  }, [applyGameState]);

  const startGame = useCallback(async (options: GameOptions) => {
    if (isRateLimitActive()) return;
    const generation = ++gameGeneration.current;
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      // Only adventure actions run the wait minigame; setup is covered by the
      // loading screen and coins cannot be spent before a hero exists.
      const newGameState = await gameApi.createGame(options);
      if (generation !== gameGeneration.current) return;
      applyGameState(newGameState);
      saveGameId(newGameState.uuid);
      setRateLimitedUntil(null);
      setCurrentScreen('scenario');
      toast({
        title: "Adventure Created!",
        description: `Welcome to Inkdeep, ${options.heroName}!`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to create game:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'setup');
        return;
      }
      toast({
        title: "Error",
        description: errorDescription(error, "Failed to create adventure. Please try again."),
        variant: "destructive"
      });
      setCurrentScreen('setup');
    }
  }, [handleRateLimit, isRateLimitActive, applyGameState]);

  const rerollScenarios = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollScenarios(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('scenario');
      toast({
        title: "Scenarios Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to reroll scenarios:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'scenario');
        return;
      }
      const recovery = await recoverGame(gameState.uuid, 'scenario', generation);
      if (generation !== gameGeneration.current) return;
      // A missing game is already explained by recoverGame.
      if (recovery === 'gone') return;
      toast({
        title: "Could Not Reroll",
        description: errorDescription(error, "Could not generate new scenarios. Please try again."),
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const rerollCharacters = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollCharacters(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('character');
      toast({
        title: "Characters Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to reroll characters:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'character');
        return;
      }
      const recovery = await recoverGame(gameState.uuid, 'character', generation);
      if (generation !== gameGeneration.current) return;
      // A missing game is already explained by recoverGame.
      if (recovery === 'gone') return;
      toast({
        title: "Could Not Reroll",
        description: errorDescription(error, "Could not generate new heroes. Please try again."),
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const selectScenario = useCallback(async (index: number) => {
    if (!gameState || !gameState.scenarios) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectScenario(
        gameState.uuid,
        index,
        gameState.scenarioOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('character');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select scenario:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'scenario');
        return;
      }
      const recovery = await recoverGame(gameState.uuid, 'scenario', generation);
      if (generation !== gameGeneration.current) return;
      // A missing game is already explained by recoverGame.
      if (recovery === 'gone') return;
      toast({
        title: "Could Not Select",
        description: errorDescription(error, "Could not open that scenario. Please try again."),
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid,
        index,
        gameState.characterOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('adventure');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select character:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'character');
        return;
      }
      const recovery = await recoverGame(gameState.uuid, 'character', generation);
      if (generation !== gameGeneration.current) return;
      // A missing game is already explained by recoverGame.
      if (recovery === 'gone') return;
      toast({
        title: "Could Not Select",
        description: errorDescription(error, "Could not choose that hero. Please try again."),
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await withWait(() => gameApi.makeChoice(gameState.uuid, choice));
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      // A fatal outcome ends the run; the defeat screen replaces the actions.
      if (updatedState.isGameOver) {
        setCurrentScreen('defeat');
      }
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to make choice:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'adventure');
        return false;
      }
      await recoverGame(gameState.uuid, 'adventure', generation);
      if (generation !== gameGeneration.current) return false;
      toast({
        title: "Action Failed",
        description: error instanceof Error ? error.message : "Could not resolve your action.",
        variant: "destructive"
      });
      return false;
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, withWait, applyGameState]);

  const purchaseItem = useCallback(async (itemId: string) => {
    if (!gameState) return false;
    const generation = gameGeneration.current;

    try {
      // Purchases never call the model, so they skip the minigame host.
      const updatedState = await gameApi.purchaseItem(gameState.uuid, itemId);
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      const bought = updatedState.shop?.find((item) => item.id === itemId);
      toast({
        title: 'Purchase Complete',
        description: bought
          ? `${bought.name} is now in your inventory.`
          : 'The item is now in your inventory.',
      });
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to buy item:', error);
      toast({
        title: 'Purchase Failed',
        description: error instanceof Error
          ? error.message
          : 'The shop could not complete that purchase.',
        variant: 'destructive',
      });
      return false;
    }
  }, [gameState, applyGameState]);

  const nextFloor = useCallback(async () => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await withWait(() => gameApi.nextFloor(gameState.uuid));
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      setRateLimitedUntil(null);

      if (updatedState.isGameComplete) {
        toast({
          title: "Adventure Complete!",
          description: `Congratulations on completing all ${updatedState.maxFloors} floors!`
        });
      }
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to advance to next floor:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'adventure');
        return false;
      }
      await recoverGame(gameState.uuid, 'adventure', generation);
      if (generation !== gameGeneration.current) return false;
      toast({
        title: "Could Not Continue",
        description: error instanceof Error ? error.message : "Could not load the next encounter.",
        variant: "destructive"
      });
      return false;
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, withWait, applyGameState]);

  const startOver = useCallback(() => {
    gameGeneration.current++;
    clearStoredGameId();
    applyGameState(null);
    pendingWaits.current = 0;
    waitToken.current = null;
    earnedCoins.current = 0;
    coinFloor.current = 0;
    setIsWaiting(false);
    setCurrentScreen('landing');
  }, [applyGameState]);

  const value: GameContextType = {
    gameState,
    gameMode,
    currentScreen,
    rateLimitedUntil,
    isWaiting,
    setGameMode,
    setCurrentScreen,
    startGame,
    setGameState: applyGameState,
    rerollScenarios,
    rerollCharacters,
    selectScenario,
    selectCharacter,
    makeChoice,
    nextFloor,
    purchaseItem,
    collectMinigameCoins,
    startOver
  };

  return (
    <GameContext.Provider value={value}>
      {children}
    </GameContext.Provider>
  );
};
