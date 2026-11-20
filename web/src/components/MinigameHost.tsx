import React, { useEffect, useRef, useState } from 'react';

import { useGame } from '../contexts/GameContext';
import { nextMinigame } from '../minigames/registry';
import type { MinigameDefinition } from '../minigames/types';

/**
 * Wait this long before showing a game, so quick responses never flash one.
 * Inside the 600-800 ms window from the design notes.
 */
export const MINIGAME_START_DELAY_MS = 700;

/**
 * Hosts a coin minigame while an LLM request is in flight.
 *
 * The host owns the timing and the lifecycle; the registry owns which game is
 * shown. Coins are collected through the game context, which banks them once
 * the wait ends - whether the request succeeded, failed, or was superseded.
 */
export const MinigameHost: React.FC = () => {
  const { gameMode, isWaiting, collectMinigameCoins } = useGame();
  const [definition, setDefinition] = useState<MinigameDefinition | null>(null);
  const [visible, setVisible] = useState(false);
  const [skipped, setSkipped] = useState(false);
  const lastMinigameId = useRef<string | null>(null);

  useEffect(() => {
    if (!isWaiting) {
      setVisible(false);
      setSkipped(false);
      setDefinition(null);
      return;
    }
    if (skipped) return;

    const timer = window.setTimeout(() => {
      const next = nextMinigame(lastMinigameId.current);
      lastMinigameId.current = next.id;
      setDefinition(next);
      setVisible(true);
    }, MINIGAME_START_DELAY_MS);

    return () => window.clearTimeout(timer);
  }, [isWaiting, skipped]);

  useEffect(() => {
    if (!visible || !definition) return;

    const timer = window.setTimeout(() => setVisible(false), definition.durationMs);
    return () => window.clearTimeout(timer);
  }, [visible, definition]);

  if (!visible || !definition) {
    return null;
  }

  const classes =
    gameMode === 'fantasy'
      ? { panel: 'border-fantasy-accent bg-fantasy-surface/95 text-fantasy-text', muted: 'text-fantasy-textMuted' }
      : { panel: 'border-fun-accent bg-fun-surface/95 text-fun-text', muted: 'text-fun-textMuted' };

  const Game = definition.component;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-40 flex justify-center px-4">
      <section
        data-testid="minigame-host"
        aria-label={`${definition.name} minigame`}
        className={`pointer-events-auto w-full max-w-sm rounded-xl border p-3 shadow-2xl ${classes.panel}`}
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="text-sm font-semibold">{definition.name}</p>
            <p className={`text-xs ${classes.muted}`}>{definition.description}</p>
          </div>
          <button
            type="button"
            onClick={() => {
              setVisible(false);
              setSkipped(true);
            }}
            className="text-xs underline underline-offset-2"
          >
            Skip
          </button>
        </div>
        <div className="mt-2">
          <Game onCoin={collectMinigameCoins} />
        </div>
      </section>
    </div>
  );
};
