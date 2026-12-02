import React from 'react';
import { Flame } from 'lucide-react';

import type { TokenBudget } from '../types/game';
import type { GameTheme } from '../theme/gameTheme';

export interface CallBudget {
  limit: number;
  remaining: number;
  /** Overrides the default shared-installation note. */
  note?: string;
  /** The server has no shared budget at all. */
  unavailable?: boolean;
}

interface LanternBudgetProps {
  tokens?: TokenBudget | null;
  /** Call-based budget for servers that do not use token accounting. */
  calls?: CallBudget | null;
  theme: GameTheme;
  className?: string;
}

/**
 * The demo's remaining fuel, told as a lantern rather than a fraction.
 *
 * Token budgets use the lantern's oil copy. Servers that limit calls instead
 * use the same gauge with call units. The gauge and flame are decorative; the
 * sentence and the progressbar's accessible values carry the actual budget.
 */
export const LanternBudget: React.FC<LanternBudgetProps> = ({
  tokens = null,
  calls = null,
  theme,
  className = '',
}) => {
  const tokenMode = Boolean(
    tokens?.enabled && tokens.limit > 0 && tokens.remaining !== null
  );
  const callMode = !tokenMode && Boolean(calls);
  if (!tokenMode && !callMode) return null;

  let limit = 0;
  let remaining = 0;
  let copy = '';
  let note = '';
  let ariaLabel = 'Demo token budget';
  let indicatorTestId = 'lantern-copy';
  let noteTestId = 'lantern-note';

  if (tokenMode && tokens) {
    limit = tokens.limit;
    remaining = tokens.remaining ?? 0;
    const percent = Math.max(
      0,
      Math.min(100, Math.round((remaining / limit) * 100))
    );
    const empty = remaining === 0;
    const low = percent <= 20;
    const runs = tokens.estimatedRuns;
    const runWord = runs === 1 ? 'run' : 'runs';

    copy = empty
      ? 'The lantern is out. It refills at midnight UTC.'
      : low && runs === 0
        ? 'The lantern is guttering — not enough oil for another full run.'
        : low && runs !== null && runs > 0
          ? `The lantern is guttering — about ${runs} ${runWord} left.`
          : runs !== null && runs > 0
            ? `The lantern has oil for about ${runs} more ${runWord}.`
            : `The lantern is at ${percent}% of today's fuel.`;
    note = empty
      ? 'Shared demo budget.'
      : 'Shared demo fuel; resets at midnight UTC.';
  } else if (calls) {
    limit = calls.unavailable ? 1 : Math.max(0, calls.limit);
    remaining = calls.unavailable
      ? 0
      : Math.max(0, Math.min(calls.remaining, limit || calls.remaining));
    const callWord = remaining === 1 ? 'call' : 'calls';
    copy = calls.unavailable
      ? 'No shared demo budget is configured on this server.'
      : remaining === 0
        ? 'The demo has used all its calls for today.'
        : `${remaining} demo ${callWord} left today.`;
    note = calls.unavailable
      ? 'Use your own key to play on this server.'
      : calls.note ?? 'Shared installation budget; resets at midnight UTC.';
    ariaLabel = 'Demo call budget';
    indicatorTestId = 'budget-indicator';
    noteTestId = 'budget-note';
  }

  const gaugeMax = limit > 0 ? limit : 1;
  const percent = Math.max(
    0,
    Math.min(100, Math.round((remaining / gaugeMax) * 100))
  );
  const empty = remaining === 0;
  const low = percent <= 20;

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
          aria-label={ariaLabel}
          aria-valuemin={0}
          aria-valuemax={gaugeMax}
          aria-valuenow={remaining}
          aria-valuetext={`${remaining} of ${gaugeMax} ${
            tokenMode ? 'tokens' : 'demo calls'
          } remaining`}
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
        data-testid={indicatorTestId}
        className={`text-[11px] font-medium uppercase tracking-[0.18em] ${
          empty ? theme.muted : theme.accent
        }`}
      >
        {copy}
      </p>
      <p
        data-testid={noteTestId}
        className={`text-[11px] leading-relaxed ${theme.muted}`}
      >
        {note}
      </p>
      <span className="sr-only">
        {remaining} of {gaugeMax} {tokenMode ? 'demo tokens' : 'demo calls'}{' '}
        remaining.
      </span>
    </div>
  );
};
