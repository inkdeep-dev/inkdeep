
import React from 'react';
import { useGame } from '../contexts/GameContext';
import { MinigameHost } from './MinigameHost';
import { LandingScreen } from './screens/LandingScreen';
import { SetupScreen } from './screens/SetupScreen';
import { LoadingScreen } from './screens/LoadingScreen';
import { ScenarioScreen } from './screens/ScenarioScreen';
import { CharacterScreen } from './screens/CharacterScreen';
import { AdventureScreen } from './screens/AdventureScreen';
import { DefeatScreen } from './screens/DefeatScreen';

export const GameContainer: React.FC = () => {
  const { currentScreen, gameMode } = useGame();

  const getModeClasses = () => {
    return gameMode === 'fantasy' 
      ? 'fantasy-mode fantasy-font' 
      : 'fun-mode fun-font';
  };

  const renderScreen = () => {
    switch (currentScreen) {
      case 'landing':
        return <LandingScreen />;
      case 'setup':
        return <SetupScreen />;
      case 'loading':
        return <LoadingScreen />;
      case 'scenario':
        return <ScenarioScreen />;
      case 'character':
        return <CharacterScreen />;
      case 'adventure':
        return <AdventureScreen />;
      case 'defeat':
        return <DefeatScreen />;
      default:
        return <LandingScreen />;
    }
  };

  return (
    <div className={`min-h-screen w-full transition-all duration-500 ${getModeClasses()}`}>
      {renderScreen()}
      <MinigameHost />
    </div>
  );
};
