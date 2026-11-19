
import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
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

  useEffect(() => {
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
        if (cancelled) return;
        setGameState(restoredState);
        setGameMode(restoredState.mode);
        setCurrentScreen(screenForGameState(restoredState));
        saveGameId(restoredState.uuid);
      } catch (restoreError) {
        if (cancelled) return;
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

  const recoverGame = useCallback(async (uuid: string, fallback: GameContextType['currentScreen']) => {
    try {
      const updatedState = await gameApi.getGame(uuid, 5_000);
      setGameState(updatedState);
      setCurrentScreen(screenForGameState(updatedState));
      saveGameId(updatedState.uuid);
    } catch (reloadError) {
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
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options);
      setGameState(newGameState);
      saveGameId(newGameState.uuid);
      setCurrentScreen('scenario');
      toast({
        title: "Adventure Created!",
        description: `Welcome to Inkdeep, ${options.heroName}!`
      });
    } catch (error) {
      console.error('Failed to create game:', error);
      toast({
        title: "Error",
        description: "Failed to create adventure. Please try again.",
        variant: "destructive"
      });
      setCurrentScreen('setup');
    }
  }, []);

  const rerollScenarios = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollScenarios(gameState.uuid);
      setGameState(updatedState);
      setCurrentScreen('scenario');
      toast({
        title: "Scenarios Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      console.error('Failed to reroll scenarios:', error);
      await recoverGame(gameState.uuid, 'scenario');
    }
  }, [gameState, recoverGame]);

  const rerollCharacters = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollCharacters(gameState.uuid);
      setGameState(updatedState);
      setCurrentScreen('character');
      toast({
        title: "Characters Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      console.error('Failed to reroll characters:', error);
      await recoverGame(gameState.uuid, 'character');
    }
  }, [gameState, recoverGame]);

  const selectScenario = useCallback(async (index: number) => {
    if (!gameState || !gameState.scenarios) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectScenario(
        gameState.uuid, index, gameState.scenarioOptionSetId
      );
      setGameState(updatedState);
      setCurrentScreen('character');
    } catch (error) {
      console.error('Failed to select scenario:', error);
      await recoverGame(gameState.uuid, 'scenario');
    }
  }, [gameState, recoverGame]);

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid, index, gameState.characterOptionSetId
      );
      setGameState(updatedState);
      setCurrentScreen('adventure');
    } catch (error) {
      console.error('Failed to select character:', error);
      await recoverGame(gameState.uuid, 'character');
    }
  }, [gameState, recoverGame]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice);
      setGameState(updatedState);
    } catch (error) {
      console.error('Failed to make choice:', error);
      await recoverGame(gameState.uuid, 'adventure');
      toast({
        title: "Action Failed",
        description: error instanceof Error ? error.message : "Could not resolve your action.",
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame]);

  const nextFloor = useCallback(async () => {
    if (!gameState) return;
    
    try {
      const updatedState = await gameApi.nextFloor(gameState.uuid);
      setGameState(updatedState);

      if (updatedState.isGameComplete) {
        toast({
          title: "Adventure Complete!",
          description: `Congratulations on completing all ${updatedState.maxFloors} floors!`
        });
      }
    } catch (error) {
      console.error('Failed to advance to next floor:', error);
      await recoverGame(gameState.uuid, 'adventure');
      toast({
        title: "Could Not Continue",
        description: error instanceof Error ? error.message : "Could not load the next encounter.",
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame]);

  const startOver = useCallback(() => {
    clearStoredGameId();
    setGameState(null);
    setCurrentScreen('landing');
  }, []);

  const value: GameContextType = {
    gameState,
    gameMode,
    currentScreen,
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
