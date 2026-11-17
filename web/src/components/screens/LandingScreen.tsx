
import React from 'react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';

export const LandingScreen: React.FC = () => {
  const { setCurrentScreen } = useGame();

  return (
    <div className="min-h-screen flex items-center justify-center bg-fantasy-gradient">
      <div 
        className="absolute inset-0 bg-cover bg-center opacity-20"
        style={{
          backgroundImage: 'url(https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?w=1920&h=1080&fit=crop)',
        }}
      />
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
            className="bg-fantasy-primary hover:bg-fantasy-primary/80 text-white px-12 py-6 text-xl font-semibold rounded-lg shadow-2xl transform hover:scale-105 transition-all duration-300 fantasy-font"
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
