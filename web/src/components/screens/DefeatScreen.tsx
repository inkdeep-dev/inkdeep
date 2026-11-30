import React, { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { RepoLink } from '../RepoLink';
import { gameTheme } from '../../theme/gameTheme';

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

  const classes = gameTheme(gameMode);
  const cta =
    'border bg-transparent transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none disabled:opacity-40';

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
      className={`relative isolate min-h-screen p-4 sm:p-6 ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="defeat" mode={gameMode} />
      <div className="relative z-10 mx-auto max-w-2xl space-y-6 pt-12 motion-reduce:animate-none animate-fade-in">
        <div className="space-y-2 text-center">
          <p className={`text-[10px] font-medium uppercase tracking-[0.3em] ${classes.accent}`}>
            The Descent Ends
          </p>
          <h1
            className={`text-4xl font-medium leading-tight tracking-tight sm:text-5xl ${classes.display} ${classes.text}`}
            data-testid="defeat-title"
          >
            You have fallen
          </h1>
          <p className={`text-lg ${classes.muted}`}>
            {gameState.heroName}'s adventure ends here.
          </p>
        </div>

        <Card className={`min-w-0 rounded-sm ${classes.panel} ${classes.text}`}>
          <CardHeader>
            <CardTitle className={`text-xl font-medium ${classes.display}`}>
              Run summary
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {gameState.lastOutcome && (
              <p
                className={`leading-relaxed break-words ${classes.text}`}
                data-testid="defeat-outcome"
              >
                {gameState.lastOutcome}
              </p>
            )}
            <dl
              data-testid="defeat-summary"
              className={`grid grid-cols-2 gap-x-4 gap-y-2 border-t pt-4 text-sm ${classes.divider} ${classes.text}`}
            >
              <dt className={classes.muted}>Hero</dt>
              <dd>{gameState.heroName}</dd>
              <dt className={classes.muted}>Floor reached</dt>
              <dd>
                {floor} of {maxFloors}
              </dd>
              <dt className={classes.muted}>Coins</dt>
              <dd>{gameState.coins ?? 0}</dd>
              <dt className={classes.muted}>Items found</dt>
              <dd>{items.length}</dd>
            </dl>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Button
            onClick={handleRestart}
            disabled={isRestarting}
            data-testid="restart-button"
            className={`${cta} h-auto rounded-sm px-8 py-3 text-[11px] font-medium uppercase tracking-[0.16em] ${classes.cta}`}
          >
            {isRestarting ? 'Starting…' : 'Try again'}
          </Button>
          <Button
            onClick={startOver}
            variant="outline"
            data-testid="defeat-home-button"
            className={`${cta} h-auto rounded-sm px-8 py-3 text-[11px] font-medium uppercase tracking-[0.16em] ${classes.secondary}`}
          >
            Back to start
          </Button>
        </div>

        <RepoLink
          theme={classes}
          lead="Built in the open — source, docs, and contribution guide on"
          className="text-center text-[11px]"
        />
      </div>
    </div>
  );
};
