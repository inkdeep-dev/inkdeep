
import React, { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { StartOverButton } from '../StartOverButton';
import { Dice1 } from 'lucide-react';

export const ScenarioScreen: React.FC = () => {
  const { gameState, gameMode, selectScenario, rerollScenarios, rateLimitedUntil } = useGame();
  const [now, setNow] = useState(() => Date.now());

  const rateLimitSeconds = typeof rateLimitedUntil === 'number'
    ? Math.max(0, Math.ceil((rateLimitedUntil - now) / 1000))
    : 0;
  const isRateLimited = rateLimitSeconds > 0;

  useEffect(() => {
    if (!isRateLimited) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isRateLimited]);

  if (!gameState || !gameState.scenarios) {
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
        button: 'bg-fantasy-primaryStrong text-white hover:brightness-95',
        rerollButton: 'border-fantasy-primary/60 bg-transparent text-fantasy-text hover:bg-fantasy-primary/25 hover:text-white'
      };
    } else {
      return {
        bg: 'bg-fun-gradient',
        card: 'bg-fun-surface border-fun-accent',
        text: 'text-fun-text',
        textMuted: 'text-fun-textMuted',
        font: 'fun-font',
        button: 'bg-fun-primaryStrong text-white hover:brightness-95',
        rerollButton: 'border-fun-primary/60 bg-transparent text-fun-text hover:bg-fun-primary/20 hover:text-fun-text'
      };
    }
  };

  const classes = getModeClasses();
  const canReroll = gameState.currentRerolls < gameState.maxRerolls;
  const rerollsLeft = gameState.maxRerolls - gameState.currentRerolls;

  return (
    <div className={`min-h-screen ${classes.bg} ${classes.font} p-4`}>
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex justify-end">
          <StartOverButton />
        </div>

        {/* Header */}
        <div className="text-center space-y-4 animate-fade-in">
          <h1 className={`text-4xl font-bold ${classes.text}`}>
            Choose Your Destiny
          </h1>
          <p className={`text-lg ${classes.textMuted}`}>
            Select the scenario that calls to your {gameState.heroName}
          </p>
          
          {isRateLimited && (
            <div
              role="status"
              className={`rounded-lg border p-3 text-sm ${
                gameMode === 'fantasy'
                  ? 'border-fantasy-accent bg-fantasy-accent/10 text-fantasy-text'
                  : 'border-fun-accent bg-fun-accent/10 text-fun-text'
              }`}
            >
              Too many requests. Try again in {rateLimitSeconds}s.
            </div>
          )}

          {/* Reroll Section */}
          <div className="flex justify-center items-center space-x-4">
            <Button
              onClick={rerollScenarios}
              disabled={!canReroll || isRateLimited}
              variant="outline"
              className={`${classes.rerollButton} transition-all duration-300 disabled:opacity-50`}
            >
              <Dice1 className="w-4 h-4 mr-2" />
              Reroll Scenarios
            </Button>
            <span className={`text-sm ${classes.textMuted}`}>
              {rerollsLeft} reroll{rerollsLeft !== 1 ? 's' : ''} remaining
            </span>
          </div>
        </div>

        {/* Scenarios */}
        <div className="grid gap-6 md:grid-cols-3">
          {gameState.scenarios.map((scenario, index) => (
            <Card
              key={index}
              className={`${classes.card} min-w-0 hover:scale-105 transition-all duration-300 cursor-pointer animate-fade-in shadow-lg`}
              style={{ animationDelay: `${index * 0.2}s` }}
            >
              <CardHeader>
                <CardTitle className={`${classes.text} text-lg`}>
                  Scenario {index + 1}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className={`${classes.text} leading-relaxed text-sm break-words`}>
                  {scenario}
                </p>
                <Button
                  onClick={() => selectScenario(index)}
                  disabled={isRateLimited}
                  className={`w-full ${classes.button} text-white transition-all duration-300`}
                >
                  Choose This Path
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
};
