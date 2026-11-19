
import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from 'react';
import { GameContextType, GameMode, GameOptions, GameState } from '../types/game';
import { gameApi } from '../utils/api';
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

function screenForGameState(game: GameState): GameContextType['currentScreen'] {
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
        setGameState(restoredState);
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
  }, []);

  const recoverGame = useCallback(async (uuid: string, fallback: GameContextType['currentScreen'], generation: number) => {
    if (generation !== gameGeneration.current) return;
    try {
      const updatedState = await gameApi.getGame(uuid, 5_000);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setCurrentScreen(screenForGameState(updatedState));
      saveGameId(updatedState.uuid);
    } catch (reloadError) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to reload game:', reloadError);
      if (isNotFound(reloadError)) {
        clearStoredGameId();
        setCurrentScreen('landing');
        toast({
          title: 'Saved adventure not found',
          description: 'The previous game is no longer available. Starting from the landing screen.'
        });
        return;
      }
      setCurrentScreen(fallback);
    }
  }, []);

  const startGame = useCallback(async (options: GameOptions) => {
    if (isRateLimitActive()) return;
    const generation = ++gameGeneration.current;
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options);
      if (generation !== gameGeneration.current) return;
      setGameState(newGameState);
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
        description: "Failed to create adventure. Please try again.",
        variant: "destructive"
      });
      setCurrentScreen('setup');
    }
  }, [handleRateLimit, isRateLimitActive]);

  const rerollScenarios = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollScenarios(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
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
      await recoverGame(gameState.uuid, 'scenario', generation);
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const rerollCharacters = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollCharacters(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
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
      await recoverGame(gameState.uuid, 'character', generation);
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const selectScenario = useCallback(async (index: number) => {
    if (!gameState || !gameState.scenarios) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectScenario(
        gameState.uuid, index, gameState.scenarioOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('character');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select scenario:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'scenario');
        return;
      }
      await recoverGame(gameState.uuid, 'scenario', generation);
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    if (isRateLimitActive()) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid, index, gameState.characterOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('adventure');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select character:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'character');
        return;
      }
      await recoverGame(gameState.uuid, 'character', generation);
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice);
      if (generation !== gameGeneration.current) return false;
      setGameState(updatedState);
      setRateLimitedUntil(null);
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
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const nextFloor = useCallback(async () => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await gameApi.nextFloor(gameState.uuid);
      if (generation !== gameGeneration.current) return false;
      setGameState(updatedState);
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
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const startOver = useCallback(() => {
    gameGeneration.current++;
    clearStoredGameId();
    setGameState(null);
    setCurrentScreen('landing');
  }, []);

  const value: GameContextType = {
    gameState,
    gameMode,
    currentScreen,
    rateLimitedUntil,
    setGameMode,
    setCurrentScreen,
    startGame,
    setGameState,
    rerollScenarios,
    rerollCharacters,
    selectScenario,
    selectCharacter,
    makeChoice,
    nextFloor,
    startOver
  };

  return (
    <GameContext.Provider value={value}>
      {children}
    </GameContext.Provider>
  );
};
