
import React from 'react';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';

export const LoadingScreen: React.FC = () => {
  const { gameMode } = useGame();

  const getModeClasses = () => {
    if (gameMode === 'fantasy') {
      return {
        bg: 'bg-fantasy-gradient',
        text: 'text-fantasy-text',
        accent: 'text-fantasy-secondary',
        font: 'fantasy-font'
      };
    } else {
      return {
        bg: 'bg-fun-gradient',
        text: 'text-fun-text',
        accent: 'text-fun-primary',
        font: 'fun-font'
      };
    }
  };

  const classes = getModeClasses();

  return (
    <div className={`relative isolate min-h-screen flex items-center justify-center ${classes.bg} ${classes.font}`}>
      <StaticScreenBackground screen="loading" mode={gameMode} />
      <div className="text-center space-y-8 animate-fade-in">
        <div className="relative">
          <div className={`text-6xl ${classes.accent} animate-spin`}>
            ⚡
          </div>
        </div>
        
        <div className="space-y-4">
          <h2 className={`text-3xl font-bold ${classes.text}`}>
            {gameMode === 'fantasy' ? 'Weaving Your Destiny' : 'Mixing Magic & Fun'}
          </h2>
          <p className={`text-xl ${classes.text} loading-dots`}>
            {gameMode === 'fantasy' 
              ? 'The arcane forces are aligning your adventure' 
              : 'The party generators are working their magic'}
          </p>
        </div>
        
        <div className="flex justify-center space-x-2">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className={`w-3 h-3 rounded-full ${
                gameMode === 'fantasy' ? 'bg-fantasy-primary' : 'bg-fun-primary'
              } animate-bounce`}
              style={{ animationDelay: `${i * 0.2}s` }}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
