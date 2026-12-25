import React from 'react';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { gameTheme } from '../../theme/gameTheme';

/**
 * Render's free tier wakes a sleeping API in about a minute. Say so, but only
 * after the wait has actually started to feel long, so a warm request never
 * flashes infrastructure copy.
 */
const COLD_START_HINT_MS = 6_000;

export const LoadingScreen: React.FC = () => {
  const { gameMode } = useGame();
  const classes = gameTheme(gameMode);
  const [coldStart, setColdStart] = React.useState(false);

  React.useEffect(() => {
    const timer = window.setTimeout(() => setColdStart(true), COLD_START_HINT_MS);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <div
      className={`relative isolate flex min-h-screen items-center justify-center ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="loading" mode={gameMode} />
      <div aria-hidden="true" className={`pointer-events-none fixed inset-0 z-0 ${classes.scrim}`} />
      <div
        role="status"
        aria-live="polite"
        aria-busy="true"
        className={`relative z-10 space-y-8 px-6 text-center motion-reduce:animate-none animate-fade-in ${classes.text}`}
      >
        {/* A slow gold ring instead of a spinning glyph: motion that suggests
            progress without the arcade energy of the old spinner. */}
        <div
          aria-hidden="true"
          className={`mx-auto h-12 w-12 rounded-full motion-reduce:animate-none animate-spin [animation-duration:2.4s] ${classes.spinner}`}
        />

        <div className="space-y-3">
          <h1 className={`text-3xl font-medium tracking-tight md:text-4xl ${classes.display}`}>
            {gameMode === 'fantasy' ? 'Weaving Your Destiny' : 'Mixing Magic & Fun'}
          </h1>
          <p className={`mx-auto max-w-md text-sm leading-relaxed md:text-base ${classes.muted} loading-dots`}>
            {gameMode === 'fantasy'
              ? 'The arcane forces are aligning your adventure'
              : 'The party generators are working their magic'}
          </p>
          {coldStart && (
            <p
              aria-live="polite"
              className={`mx-auto max-w-md text-xs leading-relaxed ${classes.muted}`}
            >
              Waking the dungeon — the free demo sleeps between visitors.
            </p>
          )}
        </div>

        <div aria-hidden="true" className="flex justify-center gap-2.5">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className={`h-1.5 w-1.5 rotate-45 motion-reduce:animate-none animate-pulse ${classes.rule}`}
              style={{ animationDelay: `${i * 0.25}s` }}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
