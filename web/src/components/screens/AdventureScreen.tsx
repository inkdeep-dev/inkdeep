
import React, { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { useGame } from '../../contexts/GameContext';

export const AdventureScreen: React.FC = () => {
  const { gameState, gameMode, makeChoice, nextFloor } = useGame();
  const [textInput, setTextInput] = useState('');

  if (!gameState) {
    return null;
  }

  const getModeClasses = () => {
    if (gameMode === 'fantasy') {
      return {
        bg: 'bg-fantasy-gradient',
        card: 'bg-fantasy-surface border-fantasy-accent',
        text: 'text-fantasy-text',
        textMuted: 'text-fantasy-textMuted',
        font: 'fantasy-font',
        button: 'bg-fantasy-primary hover:bg-fantasy-primary/80',
        inputButton: 'border-fantasy-accent text-fantasy-text hover:bg-fantasy-accent'
      };
    } else {
      return {
        bg: 'bg-fun-gradient',
        card: 'bg-fun-surface border-fun-accent',
        text: 'text-fun-text',
        textMuted: 'text-fun-textMuted',
        font: 'fun-font',
        button: 'bg-fun-primary hover:bg-fun-primary/80',
        inputButton: 'border-fun-accent text-fun-text hover:bg-fun-accent'
      };
    }
  };

  const classes = getModeClasses();
  const progressPercentage = (gameState.currentFloor / gameState.maxFloors) * 100;

  const handleTextSubmit = () => {
    if (!textInput.trim()) return;
    makeChoice(textInput.trim());
    setTextInput('');
  };

  const handleOptionClick = (option: string) => {
    makeChoice(option);
  };

  const handleNextFloor = () => {
    nextFloor();
  };

  return (
    <div className={`min-h-screen ${classes.bg} ${classes.font} p-4`}>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header with Progress */}
        <div className="text-center space-y-4 animate-fade-in">
          <div className="flex items-center justify-between">
            <h1 className={`text-2xl font-bold ${classes.text}`}>
              {gameState.heroName}'s Adventure
            </h1>
            <div className="text-right">
              <p className={`text-sm ${classes.textMuted}`}>
                Floor {gameState.currentFloor} of {gameState.maxFloors}
              </p>
              <Progress 
                value={progressPercentage} 
                className="w-32"
              />
            </div>
          </div>
          
          {/* Character Info */}
          <Card className={`${classes.card} shadow-lg`}>
            <CardContent className="p-4">
              <p className={`${classes.text} text-sm leading-relaxed`}>
                <span className="font-semibold">Your Hero:</span> {gameState.characterDescription}
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Adventure Text */}
        <Card className={`${classes.card} shadow-lg animate-fade-in`}>
          <CardHeader>
            <CardTitle className={`${classes.text} text-xl`}>
              {gameState.encounterType === 'combat' ? '⚔️ Combat Encounter' : '📖 Story Encounter'}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className={`${classes.text} leading-relaxed text-lg`}>
              {gameState.adventureText}
            </p>
          </CardContent>
        </Card>

        {/* Action Area */}
        <Card className={`${classes.card} shadow-lg animate-fade-in`}>
          <CardContent className="p-6 space-y-4">
            {gameState.isGameComplete ? (
              <div className="text-center space-y-4">
                <h3 className={`text-2xl font-bold ${classes.text}`}>
                  🎉 Adventure Complete! 🎉
                </h3>
                <Button
                  onClick={() => window.location.reload()}
                  className={`${classes.button} text-white px-8 py-3 text-lg`}
                >
                  Begin New Adventure
                </Button>
              </div>
            ) : gameState.encounterType === 'text' ? (
              <div className="space-y-4">
                <h3 className={`text-lg font-semibold ${classes.text}`}>
                  What do you do?
                </h3>
                <div className="flex space-x-2">
                  <Input
                    type="text"
                    placeholder="Describe your action..."
                    value={textInput}
                    onChange={(e) => setTextInput(e.target.value)}
                    onKeyPress={(e) => e.key === 'Enter' && handleTextSubmit()}
                    className={`flex-1 ${classes.card} ${classes.text}`}
                  />
                  <Button
                    onClick={handleTextSubmit}
                    disabled={!textInput.trim()}
                    className={`${classes.button} text-white`}
                  >
                    Act
                  </Button>
                </div>
                <div className="text-center">
                  <Button
                    onClick={handleNextFloor}
                    variant="outline"
                    className={`${classes.inputButton} mt-4`}
                  >
                    Continue to Next Floor
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <h3 className={`text-lg font-semibold ${classes.text}`}>
                  Choose your action:
                </h3>
                <div className="grid gap-3 md:grid-cols-2">
                  {gameState.options?.map((option, index) => (
                    <Button
                      key={index}
                      onClick={() => handleOptionClick(option)}
                      className={`${classes.button} text-white p-4 h-auto text-left transition-all duration-300 hover:scale-105`}
                    >
                      {option}
                    </Button>
                  ))}
                </div>
                <div className="text-center pt-4">
                  <Button
                    onClick={handleNextFloor}
                    variant="outline"
                    className={`${classes.inputButton}`}
                  >
                    Continue to Next Floor
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
