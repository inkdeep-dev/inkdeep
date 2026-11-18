
import React, { createContext, useContext, useState, useCallback } from 'react';
import { GameContextType, GameMode, GameOptions, GameState } from '../types/game';
import { gameApi } from '../utils/api';
import { toast } from '@/hooks/use-toast';

const GameContext = createContext<GameContextType | undefined>(undefined);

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

  const startGame = useCallback(async (options: GameOptions) => {
    setGameMode(options.mode);
    setCurrentScreen('loading');
    
    try {
      const newGameState = await gameApi.createGame(options);
      setGameState(newGameState);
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
      setCurrentScreen('scenario');
    }
  }, [gameState]);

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
      setCurrentScreen('character');
    }
  }, [gameState]);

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
      setCurrentScreen('scenario');
    }
  }, [gameState]);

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
      setCurrentScreen('character');
    }
  }, [gameState]);

  const makeChoice = useCallback(async (choice: string) => {
    if (!gameState) return;
    
    try {
      const updatedState = await gameApi.makeChoice(gameState.uuid, choice);
      setGameState(updatedState);
    } catch (error) {
      console.error('Failed to make choice:', error);
      try {
        const updatedState = await gameApi.getGame(gameState.uuid);
        setGameState(updatedState);
      } catch (reloadError) {
        console.error('Failed to reload game:', reloadError);
      }
      toast({
        title: "Action Failed",
        description: error instanceof Error ? error.message : "Could not resolve your action.",
        variant: "destructive"
      });
    }
  }, [gameState]);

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
      toast({
        title: "Could Not Continue",
        description: error instanceof Error ? error.message : "Could not load the next encounter.",
        variant: "destructive"
      });
    }
  }, [gameState]);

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
    nextFloor
  };

  return (
    <GameContext.Provider value={value}>
      {children}
    </GameContext.Provider>
  );
};
