
import React, { useEffect, useRef } from 'react';
import { useGame } from '../contexts/GameContext';
import { LandingScreen } from './screens/LandingScreen';
import { SetupScreen } from './screens/SetupScreen';
import { LoadingScreen } from './screens/LoadingScreen';
import { CharacterScreen } from './screens/CharacterScreen';
import { AdventureScreen } from './screens/AdventureScreen';
import { DefeatScreen } from './screens/DefeatScreen';

export const GameContainer: React.FC = () => {
  const { currentScreen, gameMode } = useGame();
  const mainRef = useRef<HTMLElement | null>(null);
  const previousScreen = useRef(currentScreen);

  useEffect(() => {
    if (previousScreen.current === currentScreen) return;
    previousScreen.current = currentScreen;
    mainRef.current?.focus({ preventScroll: true });
  }, [currentScreen]);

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
    <main
      ref={mainRef}
      tabIndex={-1}
      className={`min-h-screen w-full outline-none transition-all duration-500 motion-reduce:transition-none ${getModeClasses()}`}
    >
      {renderScreen()}
    </main>
  );
};
