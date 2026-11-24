
import React, { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { StartOverButton } from '../StartOverButton';
import { StatBlock } from '../StatBlock';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { Dice1 } from 'lucide-react';

export const CharacterScreen: React.FC = () => {
  const { gameState, gameMode, selectCharacter, rerollCharacters, rateLimitedUntil } = useGame();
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

  if (!gameState || !gameState.characters) {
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
    <div className={`relative isolate min-h-screen ${classes.bg} ${classes.font} p-4`}>
      <StaticScreenBackground screen="character" mode={gameMode} />
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex justify-end">
          <StartOverButton />
        </div>

        {/* Header */}
        <div className="text-center space-y-4 animate-fade-in">
          <h1 className={`text-4xl font-bold ${classes.text}`}>
            Choose Your Hero
          </h1>
          <p className={`text-lg ${classes.textMuted}`}>
            Who will {gameState.heroName} become in this adventure?
          </p>
          
          {/* The dungeon premise is fixed for every run. */}
          <Card className={`${classes.card} shadow-lg`}>
            <CardContent className="p-6">
              <h3 className={`text-lg font-semibold ${classes.text} mb-3`}>The Dungeon</h3>
              <p className={`${classes.text} leading-relaxed break-words`}>
                {gameState.scenarioDescription}
              </p>
            </CardContent>
          </Card>
          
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
              onClick={rerollCharacters}
              disabled={!canReroll || isRateLimited}
              variant="outline"
              className={`${classes.rerollButton} transition-all duration-300 disabled:opacity-50`}
            >
              <Dice1 className="w-4 h-4 mr-2" />
              Reroll Characters
            </Button>
            <span className={`text-sm ${classes.textMuted}`}>
              {rerollsLeft} reroll{rerollsLeft !== 1 ? 's' : ''} remaining
            </span>
          </div>
        </div>

        {/* Characters */}
        <div className="grid gap-6 md:grid-cols-3">
          {gameState.characters.map((character, index) => {
            const optionStats = gameState.characterStats?.[index];
            return (
              <Card
                key={index}
                className={`${classes.card} min-w-0 hover:scale-105 transition-all duration-300 cursor-pointer animate-fade-in shadow-lg`}
                style={{ animationDelay: `${index * 0.2}s` }}
              >
                <CardHeader>
                  <CardTitle className={`${classes.text} text-lg`}>
                    Hero Option {index + 1}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className={`${classes.text} leading-relaxed text-sm break-words`}>
                    {character}
                  </p>
                  {optionStats && (
                    <StatBlock
                      stats={optionStats}
                      className={classes.text}
                      layoutClassName="grid-cols-2"
                    />
                  )}
                  <Button
                    onClick={() => selectCharacter(index)}
                    disabled={isRateLimited}
                    className={`w-full ${classes.button} text-white transition-all duration-300`}
                  >
                    Become This Hero
                  </Button>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
};
