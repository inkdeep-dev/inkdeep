
import React, { createContext, useContext, useState, useCallback } from 'react';
import { GameContextType, GameMode, GameOptions, GameState } from '../types/game';
import { gameApi } from '../utils/api';
import { toast } from '@/hooks/use-toast';

const GameContext = createContext<GameContextType | undefined>(undefined);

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

  const recoverGame = useCallback(async (uuid: string, fallback: GameContextType['currentScreen']) => {
    try {
      const updatedState = await gameApi.getGame(uuid, 5_000);
      setGameState(updatedState);
      setCurrentScreen(
        updatedState.characterDescription ? 'adventure' :
          updatedState.scenarioDescription ? 'character' : 'scenario'
      );
    } catch (reloadError) {
      console.error('Failed to reload game:', reloadError);
      setCurrentScreen(fallback);
    }
  }, []);

  const startGame = useCallback(async (options: GameOptions) => {
    if (isRateLimitActive()) return;
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options);
      setGameState(newGameState);
      setRateLimitedUntil(null);
      setCurrentScreen('scenario');
      toast({
        title: "Adventure Created!",
        description: `Welcome to Inkdeep, ${options.heroName}!`
      });
    } catch (error) {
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
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollScenarios(gameState.uuid);
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('scenario');
      toast({
        title: "Scenarios Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      console.error('Failed to reroll scenarios:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'scenario');
        return;
      }
      await recoverGame(gameState.uuid, 'scenario');
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const rerollCharacters = useCallback(async () => {
    if (!gameState || gameState.currentRerolls >= gameState.maxRerolls) return;
    if (isRateLimitActive()) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.rerollCharacters(gameState.uuid);
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('character');
      toast({
        title: "Characters Rerolled!",
        description: `${gameState.maxRerolls - gameState.currentRerolls - 1} rerolls remaining.`
      });
    } catch (error) {
      console.error('Failed to reroll characters:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'character');
        return;
      }
      await recoverGame(gameState.uuid, 'character');
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const selectScenario = useCallback(async (index: number) => {
    if (!gameState || !gameState.scenarios) return;
    if (isRateLimitActive()) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectScenario(
        gameState.uuid, index, gameState.scenarioOptionSetId
      );
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('character');
    } catch (error) {
      console.error('Failed to select scenario:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'scenario');
        return;
      }
      await recoverGame(gameState.uuid, 'scenario');
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const selectCharacter = useCallback(async (index: number) => {
    if (!gameState || !gameState.characters) return;
    if (isRateLimitActive()) return;
    
    setCurrentScreen('loading');
    try {
      const updatedState = await gameApi.selectCharacter(
        gameState.uuid, index, gameState.characterOptionSetId
      );
      setGameState(updatedState);
      setRateLimitedUntil(null);
      setCurrentScreen('adventure');
    } catch (error) {
      console.error('Failed to select character:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'character');
        return;
      }
      await recoverGame(gameState.uuid, 'character');
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return false;
    if (isRateLimitActive()) return false;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice);
      setGameState(updatedState);
      setRateLimitedUntil(null);
      return true;
    } catch (error) {
      console.error('Failed to make choice:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'adventure');
        return false;
      }
      await recoverGame(gameState.uuid, 'adventure');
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
    
    try {
      const updatedState = await gameApi.nextFloor(gameState.uuid);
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
      console.error('Failed to advance to next floor:', error);
      if (isRateLimitError(error)) {
        handleRateLimit(error, 'adventure');
        return false;
      }
      await recoverGame(gameState.uuid, 'adventure');
      toast({
        title: "Could Not Continue",
        description: error instanceof Error ? error.message : "Could not load the next encounter.",
        variant: "destructive"
      });
      return false;
    }
  }, [gameState, recoverGame, handleRateLimit, isRateLimitActive]);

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
    nextFloor
  };

  return (
    <GameContext.Provider value={value}>
      {children}
    </GameContext.Provider>
  );
};
