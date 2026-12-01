import React from 'react';
import { Flame } from 'lucide-react';

import type { TokenBudget } from '../types/game';
import type { GameTheme } from '../theme/gameTheme';

interface LanternBudgetProps {
  tokens: TokenBudget;
  theme: GameTheme;
  className?: string;
}

/**
 * The demo's remaining fuel, told as a lantern rather than a fraction.
 *
 * The gauge and flame are decorative; the sentence and the progressbar's
 * accessible values carry the actual budget.
 */
export const LanternBudget: React.FC<LanternBudgetProps> = ({
  tokens,
  theme,
  className = '',
}) => {
  if (!tokens.enabled || tokens.limit <= 0 || tokens.remaining === null) {
    return null;
  }

  const percent = Math.max(
    0,
    Math.min(100, Math.round((tokens.remaining / tokens.limit) * 100))
  );
  const empty = tokens.remaining === 0;
  const low = percent <= 20;
  const runs = tokens.estimatedRuns;
  const runWord = runs === 1 ? 'run' : 'runs';

  const copy = empty
    ? 'The lantern is out. It refills at midnight UTC.'
    : low && runs === 0
      ? 'The lantern is guttering — not enough oil for another full run.'
      : low && runs !== null && runs > 0
        ? `The lantern is guttering — about ${runs} ${runWord} left.`
        : runs !== null && runs > 0
          ? `The lantern has oil for about ${runs} more ${runWord}.`
          : `The lantern is at ${percent}% of today's fuel.`;

  return (
    <div
      aria-live="polite"
      data-testid="lantern-budget"
      className={`space-y-2 ${className}`.trim()}
    >
      <div className="flex items-center justify-center gap-2.5">
        <Flame
          aria-hidden="true"
          strokeWidth={1.5}
          className={`h-4 w-4 shrink-0 ${theme.accent} ${
            empty
              ? 'opacity-30'
              : low
                ? 'animate-pulse opacity-60 motion-reduce:animate-none'
                : ''
          }`.trim()}
        />
        <div
          role="progressbar"
          aria-label="Demo token budget"
          aria-valuemin={0}
          aria-valuemax={tokens.limit}
          aria-valuenow={tokens.remaining}
          aria-valuetext={`${tokens.remaining} of ${tokens.limit} tokens remaining`}
          data-testid="lantern-gauge"
          className={`h-1.5 w-44 overflow-hidden rounded-full ${theme.progressTrack}`}
        >
          <div
            data-testid="lantern-fill"
            className={`h-full rounded-full transition-[width] duration-700 ease-out motion-reduce:transition-none ${theme.progressFill}`}
            style={{ width: `${percent}%` }}
          />
        </div>
        <span className={`text-[11px] font-medium tabular-nums ${theme.muted}`}>
          {percent}%
        </span>
      </div>

      <p
        data-testid="lantern-copy"
        className={`text-[11px] font-medium uppercase tracking-[0.18em] ${
          empty ? theme.muted : theme.accent
        }`}
      >
        {copy}
      </p>
      <p
        data-testid="lantern-note"
        className={`text-[11px] leading-relaxed ${theme.muted}`}
      >
        {empty
          ? 'Shared demo budget.'
          : 'Shared demo fuel; resets at midnight UTC.'}
      </p>
      <span className="sr-only">
        {tokens.remaining} of {tokens.limit} demo tokens remaining.
      </span>
    </div>
  );
};
