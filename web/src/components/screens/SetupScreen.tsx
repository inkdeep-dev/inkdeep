
import React, { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { GameMode, GameOptions } from '../../types/game';

export const SetupScreen: React.FC = () => {
  const { startGame, gameMode, setGameMode } = useGame();
  const [heroName, setHeroName] = useState('');

  const handleModeChange = (mode: GameMode) => {
    setGameMode(mode);
  };

  const handleStartGame = () => {
    if (!heroName.trim()) {
      return;
    }
    
    const options: GameOptions = {
      mode: gameMode,
      heroName: heroName.trim()
    };
    
    startGame(options);
  };

  const getModeClasses = () => {
    if (gameMode === 'fantasy') {
      return {
        bg: 'bg-fantasy-gradient',
        card: 'bg-fantasy-surface border-fantasy-accent',
        text: 'text-fantasy-text',
        textMuted: 'text-fantasy-textMuted',
        font: 'fantasy-font'
      };
    } else {
      return {
        bg: 'bg-fun-gradient',
        card: 'bg-fun-surface border-fun-accent',
        text: 'text-fun-text',
        textMuted: 'text-fun-textMuted',
        font: 'fun-font'
      };
    }
  };

  const classes = getModeClasses();

  return (
    <div className={`min-h-screen flex items-center justify-center ${classes.bg} ${classes.font} transition-all duration-500`}>
      <Card className={`w-full max-w-md ${classes.card} shadow-2xl animate-fade-in`}>
        <CardHeader className="text-center space-y-4">
          <CardTitle className={`text-3xl font-bold ${classes.text}`}>
            Prepare Your Journey
          </CardTitle>
          <p className={`${classes.textMuted}`}>
            Choose your adventure style and name your hero
          </p>
        </CardHeader>
        
        <CardContent className="space-y-6">
          <div className="space-y-4">
            <h3 className={`text-lg font-semibold ${classes.text}`}>Adventure Mode</h3>
            <div className="grid grid-cols-2 gap-4">
              <Button
                variant={gameMode === 'fantasy' ? 'default' : 'outline'}
                onClick={() => handleModeChange('fantasy')}
                className={`h-20 flex flex-col space-y-2 ${
                  gameMode === 'fantasy' 
                    ? 'bg-fantasy-primary text-white' 
                    : 'border-fantasy-accent text-fantasy-text hover:bg-fantasy-accent'
                } transition-all duration-300`}
              >
                <span className="text-lg font-bold">🌙</span>
                <span>Fantasy Mode</span>
              </Button>
              
              <Button
                variant={gameMode === 'fun' ? 'default' : 'outline'}
                onClick={() => handleModeChange('fun')}
                className={`h-20 flex flex-col space-y-2 ${
                  gameMode === 'fun' 
                    ? 'bg-fun-primary text-white' 
                    : 'border-fun-accent text-fun-text hover:bg-fun-accent'
                } transition-all duration-300`}
              >
                <span className="text-lg font-bold">🎨</span>
                <span>Fun Mode</span>
              </Button>
            </div>
          </div>
          
          <div className="space-y-2">
            <label htmlFor="heroName" className={`text-sm font-medium ${classes.text}`}>
              Hero Name
            </label>
            <Input
              id="heroName"
              type="text"
              placeholder="Enter your hero's name..."
              value={heroName}
              onChange={(e) => setHeroName(e.target.value)}
              className={`${classes.card} ${classes.text} border-2 focus:ring-2 ${
                gameMode === 'fantasy' 
                  ? 'focus:ring-fantasy-primary border-fantasy-accent' 
                  : 'focus:ring-fun-primary border-fun-accent'
              }`}
              maxLength={30}
            />
          </div>
          
          <Button
            onClick={handleStartGame}
            disabled={!heroName.trim()}
            className={`w-full py-3 text-lg font-semibold ${
              gameMode === 'fantasy'
                ? 'bg-fantasy-primary hover:bg-fantasy-primary/80'
                : 'bg-fun-primary hover:bg-fun-primary/80'
            } text-white transition-all duration-300 transform hover:scale-105 disabled:opacity-50 disabled:hover:scale-100`}
          >
            Embark on Adventure
          </Button>
        </CardContent>
      </Card>
    </div>
  );
};
