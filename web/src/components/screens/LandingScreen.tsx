
import React from 'react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';

export const LandingScreen: React.FC = () => {
  const { gameMode, setCurrentScreen } = useGame();

  return (
    <div className="relative isolate min-h-screen flex items-center justify-center bg-fantasy-gradient">
      <StaticScreenBackground screen="landing" mode={gameMode} />
      <div className="relative z-10 text-center space-y-8 animate-fade-in">
        <div className="space-y-4">
          <h1 className="text-6xl md:text-8xl font-bold text-fantasy-secondary fantasy-font tracking-wider animate-pulse-glow">
            INKDEEP
          </h1>
          <p className="text-xl md:text-2xl text-fantasy-text font-medium">
            The First Fully Auto-Generated Dungeon Crawler
          </p>
          <p className="text-lg text-fantasy-textMuted max-w-2xl mx-auto leading-relaxed">
            Embark on an endless adventure where every story, character, and encounter 
            is uniquely crafted by artificial intelligence. No two journeys are ever the same.
          </p>
        </div>
        
        <div className="pt-8">
          <Button
            onClick={() => setCurrentScreen('setup')}
            className="bg-fantasy-primaryStrong hover:brightness-95 text-white px-12 py-6 text-xl font-semibold rounded-lg shadow-2xl transform hover:scale-105 transition-all duration-300 fantasy-font"
          >
            Start Your Adventure
          </Button>
        </div>
        
        <div className="pt-4 text-fantasy-textMuted">
          <p className="text-sm">Powered by Advanced AI • Infinite Possibilities</p>
        </div>
      </div>
    </div>
  );
};
