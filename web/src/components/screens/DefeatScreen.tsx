import React, { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';

/**
 * The terminal screen shown when the hero's health reaches zero.
 *
 * It replaces the action card entirely: no choice, shop, or floor advance is
 * offered, because the service rejects them once a run is over. Restarting
 * either begins a fresh adventure with the same hero or returns to the start.
 */
export const DefeatScreen: React.FC = () => {
  const { gameState, gameMode, startGame, startOver } = useGame();
  const [isRestarting, setIsRestarting] = useState(false);

  if (!gameState) {
    return null;
  }

  const classes =
    gameMode === 'fantasy'
      ? {
          bg: 'bg-fantasy-gradient',
          card: 'bg-fantasy-surface border-fantasy-accent',
          text: 'text-fantasy-text',
          textMuted: 'text-fantasy-textMuted',
          font: 'fantasy-font',
          button: 'bg-fantasy-primaryStrong text-white hover:brightness-95',
          outline: 'border-fantasy-primary/60 bg-transparent text-fantasy-text hover:bg-fantasy-primary/25 hover:text-white',
        }
      : {
          bg: 'bg-fun-gradient',
          card: 'bg-fun-surface border-fun-accent',
          text: 'text-fun-text',
          textMuted: 'text-fun-textMuted',
          font: 'fun-font',
          button: 'bg-fun-primaryStrong text-white hover:brightness-95',
          outline: 'border-fun-primary/60 bg-transparent text-fun-text hover:bg-fun-primary/20 hover:text-fun-text',
        };

  const items = gameState.items ?? [];
  const floor = gameState.currentFloor;
  const maxFloors = gameState.maxFloors;

  const handleRestart = async () => {
    if (isRestarting) return;
    setIsRestarting(true);
    try {
      await startGame({ mode: gameMode, heroName: gameState.heroName });
    } finally {
      setIsRestarting(false);
    }
  };

  return (
    <div
      data-testid="defeat-screen"
      className={`relative isolate min-h-screen ${classes.bg} ${classes.font} p-4`}
    >
      <StaticScreenBackground screen="defeat" mode={gameMode} />
      <div className="max-w-2xl mx-auto space-y-6 pt-12 animate-fade-in">
        <div className="text-center space-y-2">
          <h1 className={`text-4xl font-bold ${classes.text}`} data-testid="defeat-title">
            You have fallen
          </h1>
          <p className={`${classes.textMuted} text-lg`}>
            {gameState.heroName}'s adventure ends here.
          </p>
        </div>

        <Card className={`${classes.card} min-w-0 shadow-lg`}>
          <CardHeader>
            <CardTitle className={`${classes.text} text-xl`}>Run summary</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {gameState.lastOutcome && (
              <p
                className={`${classes.text} leading-relaxed break-words`}
                data-testid="defeat-outcome"
              >
                {gameState.lastOutcome}
              </p>
            )}
            <dl
              data-testid="defeat-summary"
              className={`grid grid-cols-2 gap-x-4 gap-y-2 text-sm ${classes.text}`}
            >
              <dt className={classes.textMuted}>Hero</dt>
              <dd>{gameState.heroName}</dd>
              <dt className={classes.textMuted}>Floor reached</dt>
              <dd>
                {floor} of {maxFloors}
              </dd>
              <dt className={classes.textMuted}>Coins</dt>
              <dd>{gameState.coins ?? 0}</dd>
              <dt className={classes.textMuted}>Items found</dt>
              <dd>{items.length}</dd>
            </dl>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button
            onClick={handleRestart}
            disabled={isRestarting}
            data-testid="restart-button"
            className={`${classes.button} text-white px-8 py-3 text-lg`}
          >
            {isRestarting ? 'Starting…' : 'Try again'}
          </Button>
          <Button
            onClick={startOver}
            variant="outline"
            data-testid="defeat-home-button"
            className={`${classes.outline} px-8 py-3 text-lg`}
          >
            Back to start
          </Button>
        </div>
      </div>
    </div>
  );
};
