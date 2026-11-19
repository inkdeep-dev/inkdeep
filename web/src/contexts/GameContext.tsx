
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
    const generation = ++gameGeneration.current;
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options);
      if (generation !== gameGeneration.current) return;
      setGameState(newGameState);
      saveGameId(newGameState.uuid);
      setCurrentScreen('scenario');
      toast({
        title: "Adventure Created!",
        description: `Welcome to Inkdeep, ${options.heroName}!`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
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
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollScenarios(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setCurrentScreen('scenario');
      toast({
        title: "Scenarios Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to reroll scenarios:', error);
      await recoverGame(gameState.uuid, 'scenario', generation);
    }
  }, [gameState, recoverGame]);

  const rerollCharacters = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollCharacters(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setCurrentScreen('character');
      toast({
        title: "Characters Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to reroll characters:', error);
      await recoverGame(gameState.uuid, 'character', generation);
    }
  }, [gameState, recoverGame]);

  const selectScenario = useCallback(async (index: number) => {
    if (!gameState || !gameState.scenarios) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectScenario(
        gameState.uuid, index, gameState.scenarioOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setCurrentScreen('character');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select scenario:', error);
      await recoverGame(gameState.uuid, 'scenario', generation);
    }
  }, [gameState, recoverGame]);

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    
    const generation = gameGeneration.current;
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid, index, gameState.characterOptionSetId
      );
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
      setCurrentScreen('adventure');
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to select character:', error);
      await recoverGame(gameState.uuid, 'character', generation);
    }
  }, [gameState, recoverGame]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to make choice:', error);
      await recoverGame(gameState.uuid, 'adventure', generation);
      if (generation !== gameGeneration.current) return;
      toast({
        title: "Action Failed",
        description: error instanceof Error ? error.message : "Could not resolve your action.",
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame]);

  const nextFloor = useCallback(async () => {
    if (!gameState) return;
    const generation = gameGeneration.current;
    
    try {
      const updatedState = await gameApi.nextFloor(gameState.uuid);
      if (generation !== gameGeneration.current) return;
      setGameState(updatedState);

      if (updatedState.isGameComplete) {
        toast({
          title: "Adventure Complete!",
          description: `Congratulations on completing all ${updatedState.maxFloors} floors!`
        });
      }
    } catch (error) {
      if (generation !== gameGeneration.current) return;
      console.error('Failed to advance to next floor:', error);
      await recoverGame(gameState.uuid, 'adventure', generation);
      if (generation !== gameGeneration.current) return;
      toast({
        title: "Could Not Continue",
        description: error instanceof Error ? error.message : "Could not load the next encounter.",
        variant: "destructive"
      });
    }
  }, [gameState, recoverGame]);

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
