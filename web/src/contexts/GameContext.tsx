
import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from 'react';
import {
  ByokSettings,
  GameContextType,
  GameMode,
  GameOptions,
  GameState,
  ProviderId,
  RateLimitNotice,
  RecentRun,
} from '../types/game';
import { ApiError, gameApi } from '../utils/api';
import {
  isValidRunId,
  readRecentRuns,
  rememberRun,
  removeRecentRun,
} from '../utils/recentRuns';
import { toast } from '@/hooks/use-toast';

const GAME_ID_STORAGE_KEY = 'inkdeep.gameId';
const BYOK_STORAGE_KEY = 'inkdeep.byok';
const GAME_ID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const PROVIDER_IDS: ProviderId[] = ['openai', 'groq', 'gemini'];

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

function isByokSettings(value: unknown): value is ByokSettings {
  if (typeof value !== 'object' || value === null) return false;
  const candidate = value as Partial<ByokSettings>;
  return (
    PROVIDER_IDS.includes(candidate.provider as ProviderId) &&
    typeof candidate.supplied === 'string' &&
    candidate.supplied.length > 0 &&
    typeof candidate.model === 'string'
  );
}

/** Read the opt-in per-tab credential, discarding a malformed stored value. */
function readStoredByok(): ByokSettings | null {
  try {
    const raw = getSessionStorage()?.getItem(BYOK_STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isByokSettings(parsed)) {
      getSessionStorage()?.removeItem(BYOK_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function saveStoredByok(settings: ByokSettings) {
  try {
    getSessionStorage()?.setItem(BYOK_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Remembering is best-effort when storage is unavailable.
  }
}

function clearStoredByok() {
  try {
    getSessionStorage()?.removeItem(BYOK_STORAGE_KEY);
  } catch {
    // Forget must not throw when storage is unavailable.
  }
}

function screenForGameState(game: GameState): GameContextType['currentScreen'] {
  // A fatal check stays on the adventure screen while a reroll can still undo it.
  if (game.isGameOver && !game.canReroll) {
    return 'defeat';
  }
  if (game.isGameComplete || game.characterDescription) {
    return 'adventure';
  }
  // The scenario is fixed, so a new game always starts at the hero choice.
  return 'character';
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

/**
 * Limits that stay exhausted for hours or until a key changes. These should
 * explain the quota and offer a personal key, not start a countdown lockout.
 * Unknown or missing scopes keep the original short-cooldown behavior.
 */
const QUOTA_SCOPES = new Set(['daily', 'daily-ip', 'daily-ip-byok', 'daily-token', 'provider-quota', 'game']);
const UNRECOVERABLE_QUOTA_SCOPES = new Set(['daily-ip-byok', 'game']);

const rateLimitScope = (error: unknown): string | null => {
  if (typeof error === 'object' && error !== null) {
    const scope = (error as { rateLimitScope?: unknown }).rateLimitScope;
    if (typeof scope === 'string' && scope.trim()) {
      return scope.trim().toLowerCase();
    }
  }
  return null;
};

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
  const [quotaNotice, setQuotaNotice] = useState<RateLimitNotice | null>(null);
  // The credential is memory-only unless the player explicitly opts into
  // session storage. localStorage is never used.
  const [byok, setByokState] = useState<ByokSettings | null>(() => readStoredByok());
  const [byokRemembered, setByokRememberedState] = useState<boolean>(
    () => readStoredByok() !== null
  );
  const [recentRuns, setRecentRuns] = useState<RecentRun[]>(() => readRecentRuns());
  // Action callbacks stay stable while still seeing the latest credential.
  const byokRef = useRef<ByokSettings | null>(byok);
  byokRef.current = byok;

  const setByok = useCallback((settings: ByokSettings | null) => {
    byokRef.current = settings;
    setByokState(settings);
    if (!settings) {
      clearStoredByok();
    } else {
      // A new key can bypass a shared demo quota, so clear its explanation.
      setQuotaNotice(null);
      if (byokRemembered) {
        saveStoredByok(settings);
      }
    }
  }, [byokRemembered]);

  const setByokRemembered = useCallback((remembered: boolean) => {
    setByokRememberedState(remembered);
    if (!remembered) {
      clearStoredByok();
    } else if (byokRef.current) {
      saveStoredByok(byokRef.current);
    }
  }, []);

  const forgetByok = useCallback(() => {
    byokRef.current = null;
    setByokState(null);
    setByokRememberedState(false);
    clearStoredByok();
  }, []);

  const applyGameState = useCallback((next: GameState | null) => {
    setGameState(next);
    if (next) setRecentRuns(rememberRun(next));
  }, []);

  const handleRateLimit = useCallback((error: unknown, fallback: GameContextType['currentScreen']) => {
    const message = error instanceof Error
      ? error.message
      : "Too many requests. Please wait and try again.";
    const scope = rateLimitScope(error);

    if (scope && QUOTA_SCOPES.has(scope)) {
      // Exhausted quotas do not reset in a minute, so skip the countdown and
      // surface the real limit with a way to bring a personal key.
      setRateLimitedUntil(null);
      setQuotaNotice({
        scope,
        message,
        recoverable: !UNRECOVERABLE_QUOTA_SCOPES.has(scope),
      });
      setCurrentScreen(fallback);
      toast({
        title: scope === 'game'
          ? 'Adventure Limit Reached'
          : byokRef.current
            ? 'Key Limit Reached'
            : 'Demo Limit Reached',
        description: message,
      });
      return;
    }

    setQuotaNotice(null);
    setRateLimitedUntil(Date.now() + retryAfterSeconds(error) * 1000);
    setCurrentScreen(fallback);
    toast({
      title: scope === 'provider' ? "Rate Limited" : "Slow Down",
      description: message,
      variant: "destructive"
    });
  }, []);

  const isRateLimitActive = useCallback(
    () => Boolean(quotaNotice) || (typeof rateLimitedUntil === 'number' && rateLimitedUntil > Date.now()),
    [quotaNotice, rateLimitedUntil]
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
        const restoredState = await gameApi.getGame(storedId, 5_000, byokRef.current);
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
      const updatedState = await gameApi.getGame(uuid, 5_000, byokRef.current);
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

  const forgetRun = useCallback((uuid: string) => {
    setRecentRuns(removeRecentRun(uuid));
  }, []);

  const continueRun = useCallback(async (uuid: string) => {
    if (!isValidRunId(uuid)) {
      forgetRun(uuid);
      toast({
        title: 'Saved adventure cleared',
        description: 'That run reference was invalid and was removed from recent runs.'
      });
      return false;
    }
    const generation = ++gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const restoredState = await gameApi.getGame(uuid, 5_000, byokRef.current);
      if (generation !== gameGeneration.current) return false;
      applyGameState(restoredState);
      setGameMode(restoredState.mode);
      setCurrentScreen(screenForGameState(restoredState));
      saveGameId(restoredState.uuid);
      setRateLimitedUntil(null);
      setQuotaNotice(null);
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to resume recent run:', error);
      if (isNotFound(error)) {
        forgetRun(uuid);
        setCurrentScreen('landing');
        toast({
          title: 'Saved adventure not found',
          description: 'That run is no longer available and was removed from recent runs.'
        });
        return false;
      }
      setCurrentScreen('landing');
      toast({
        title: 'Could not resume adventure',
        description: 'The game server could not be reached. Try again from the landing screen.'
      });
      return false;
    }
  }, [applyGameState, forgetRun]);

  const startGame = useCallback(async (options: GameOptions) => {
    if (isRateLimitActive()) return;
    const generation = ++gameGeneration.current;
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options, byokRef.current);
      if (generation !== gameGeneration.current) return;
      applyGameState(newGameState);
      saveGameId(newGameState.uuid);
      setRateLimitedUntil(null);
      setQuotaNotice(null);
      setCurrentScreen('character');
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

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid,
        index,
        gameState.characterOptionSetId,
        byokRef.current
      );
      if (generation !== gameGeneration.current) return;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setQuotaNotice(null);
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

  const makeChoice = useCallback(async (choice: string, useFlourish = false) => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice, useFlourish, byokRef.current);
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setQuotaNotice(null);
      // A fatal check keeps the adventure screen alive while a reroll is offered.
      setCurrentScreen(screenForGameState(updatedState));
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
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const purchaseItem = useCallback(async (itemId: string) => {
    if (!gameState) return false;
    const generation = gameGeneration.current;

    try {
      const updatedState = await gameApi.purchaseItem(gameState.uuid, itemId, byokRef.current);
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

  const useItem = useCallback(async (itemId: string) => {
    if (!gameState) return false;
    const generation = gameGeneration.current;
    const itemName = gameState.items.find((item) => item.id === itemId)?.name ?? 'Item';

    try {
      const updatedState = await gameApi.useItem(gameState.uuid, itemId, byokRef.current);
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      const healed = Math.max(0, (updatedState.health ?? 0) - (gameState.health ?? 0));
      toast({
        title: 'Item Used',
        description: healed > 0
          ? `${itemName} restored ${healed} health.`
          : `${itemName} used.`,
      });
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to use item:', error);
      toast({
        title: 'Item Failed',
        description: error instanceof Error
          ? error.message
          : 'The item could not be used.',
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
      const updatedState = await gameApi.nextFloor(gameState.uuid, byokRef.current);
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setQuotaNotice(null);

      // The completion screen already marks the end of the run, so no toast.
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
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const rerollCheck = useCallback(async () => {
    if (!gameState || !gameState.canReroll) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    const fallback = screenForGameState(gameState);

    try {
      const updatedState = await gameApi.rerollCheck(gameState.uuid, byokRef.current);
      if (generation !== gameGeneration.current) return false;
      applyGameState(updatedState);
      setRateLimitedUntil(null);
      setQuotaNotice(null);
      setCurrentScreen(screenForGameState(updatedState));
      return true;
    } catch (error) {
      if (generation !== gameGeneration.current) return false;
      console.error('Failed to reroll check:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, fallback);
        return false;
      }
      const recovery = await recoverGame(gameState.uuid, fallback, generation);
      if (generation !== gameGeneration.current) return false;
      // A missing game is already explained by recoverGame.
      if (recovery === 'gone') return false;
      toast({
        title: "Could Not Reroll",
        description: errorDescription(error, "Could not reroll that check. Please try again."),
        variant: "destructive"
      });
      return false;
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive, applyGameState]);

  const startOver = useCallback(() => {
    gameGeneration.current++;
    clearStoredGameId();
    applyGameState(null);
    setQuotaNotice(null);
    setCurrentScreen('landing');
  }, [applyGameState]);

  const value: GameContextType = {
    gameState,
    gameMode,
    currentScreen,
    rateLimitedUntil,
    quotaNotice,
    byok,
    byokRemembered,
    recentRuns,
    setGameMode,
    setCurrentScreen,
    setByok,
    setByokRemembered,
    forgetByok,
    startGame,
    setGameState: applyGameState,
    selectCharacter,
    makeChoice,
    nextFloor,
    rerollCheck,
    purchaseItem,
    useItem,
    continueRun,
    forgetRun,
    startOver
  };

  return (
    <GameContext.Provider value={value}>
      {children}
    </GameContext.Provider>
  );
};
