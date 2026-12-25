import React from 'react';

import type { SharedBudgetRead } from '../hooks/useSharedBudget';
import type { Budget, ProviderBudget, TokenBudget } from '../types/game';
import type { GameTheme } from '../theme/gameTheme';

/** Deliberately uneven, so the shelf reads as objects rather than a meter. */
const CANDLE_HEIGHTS = [14, 18, 12, 16, 15, 11, 13, 10];

/** The shelf is exactly as long as its tallest row of candles. */
const CANDLES = CANDLE_HEIGHTS.length;

/** At or below this share the vigil is treated as running low. */
const LOW_SHARE = 0.2;

const MIDNIGHT = 'Refills at midnight UTC.';

type Tone = 'calm' | 'low' | 'spent';

interface Vigil {
  /** Burning candles, or null when this server has no shared budget to divide. */
  lit: number | null;
  statement: string;
  note?: string;
  tone: Tone;
}

const clampShare = (value: number) => Math.min(1, Math.max(0, value));

/**
 * A share of the pool, told as candles. Anything left keeps one candle
 * burning, so rounding never turns a small remainder into "spent".
 */
const toCandles = (share: number) =>
  share <= 0
    ? 0
    : Math.max(1, Math.min(CANDLES, Math.round(share * CANDLES)));

const toneFor = (share: number): Tone =>
  share <= 0 ? 'spent' : share <= LOW_SHARE ? 'low' : 'calm';

/** Render a provider reset window such as "12m57.599s" as readable text. */
function resetClause(value: string | null): string | null {
  if (!value) return null;
  if (/ms\s*$/.test(value)) return 'in under a second';

  const hours = /(\d+)h/.exec(value);
  const minutes = /(\d+)m/.exec(value);
  const seconds = /(\d+(?:\.\d+)?)s/.exec(value);
  const carried = seconds !== null && Number(seconds[1]) >= 30 ? 1 : 0;
  const totalMinutes =
    (hours ? Number(hours[1]) * 60 : 0) + (minutes ? Number(minutes[1]) : 0) + carried;

  if (totalMinutes > 0) return `in about ${totalMinutes} min`;
  if (seconds) return `in under ${Math.max(1, Math.ceil(Number(seconds[1])))} s`;
  return null;
}

/**
 * The provider's own quota, which is the only figure that reflects the real
 * account: request headers are per day, while the token header is per minute.
 */
function providerVigil(provider: ProviderBudget): Vigil | null {
  const limit = provider.limitRequests;
  const remaining = provider.remainingRequests;
  if (remaining === null || limit === null || limit <= 0) return null;

  const share = clampShare(remaining / limit);
  const reset = resetClause(provider.resetRequests);
  const note = reset
    ? `Reported by the model provider; refills ${reset}.`
    : 'Reported by the model provider.';

  if (remaining <= 0) {
    return {
      lit: 0,
      tone: 'spent',
      statement: 'The shared key has no requests left right now.',
      note,
    };
  }

  // The request count alone overpromises: one run costs several calls, so the
  // server divides the remaining requests by that estimate.
  const runs = provider.estimatedRuns;
  const runClause =
    runs === null
      ? '.'
      : runs === 0
        ? ' — not enough left for a full run.'
        : ` — about ${runs} more ${runs === 1 ? 'run' : 'runs'}.`;

  return {
    lit: toCandles(share),
    tone: toneFor(share),
    statement: `The shared key has ${remaining.toLocaleString('en-US')} of ${limit.toLocaleString('en-US')} requests left${runClause}`,
    note,
  };
}

/**
 * The call-budget fallback, for servers that do not meter tokens.
 *
 * The provider can report a shared org-wide quota that runs out before the
 * server's own counter, so the lower of the two is what gets described.
 */
function callVigil(budget: Budget): Vigil | null {
  const remaining = budget.remaining;
  if (remaining === null) return null;

  const providerRemaining = budget.provider?.remainingRequests ?? null;
  const serverRemaining =
    budget.limit > 0 ? Math.max(0, budget.limit - budget.used) : null;
  const providerBinding =
    providerRemaining !== null &&
    (serverRemaining === null || providerRemaining < serverRemaining);

  const total =
    providerBinding && budget.limit <= 0
      ? budget.provider?.limitRequests ?? null
      : budget.limit > 0
        ? budget.limit
        : null;

  if (remaining === 0) {
    return {
      lit: 0,
      tone: 'spent',
      statement: "Today's demo calls are used up. They return at midnight.",
    };
  }

  const share =
    total !== null && total > 0 ? clampShare(remaining / total) : null;

  const note = providerBinding
    ? serverRemaining === null
      ? "The model provider's shared quota."
      : "The model provider's shared quota is lower right now."
    : MIDNIGHT;

  const statement =
    total === null
      ? `${remaining} demo ${remaining === 1 ? 'call' : 'calls'} left today.`
      : `${remaining} of ${total} demo calls are left today.`;

  return {
    lit: share === null ? null : toCandles(share),
    tone: share === null ? 'calm' : toneFor(share),
    statement,
    note,
  };
}

/**
 * A spent token backstop blocks every call, so it still gets a line even
 * though the landing page never presents the local token counter as a budget.
 */
function spentTokenVigil(tokens: TokenBudget): Vigil | null {
  if (!tokens.enabled || tokens.remaining === null || tokens.remaining > 0) {
    return null;
  }
  return {
    lit: 0,
    tone: 'spent',
    statement:
      "This instance's token backstop is spent, so model calls fail until midnight UTC.",
    note: 'It starts over on restart. Use your own key to keep playing.',
  };
}

function readVigil(budget: Budget): Vigil | null {
  // Nothing capped means there is no shared budget to display.
  if (!budget.capped) return null;

  // A spent token backstop fails every call, so it outranks the other figures.
  const spent = spentTokenVigil(budget.tokens);
  if (spent) return spent;

  // The provider's request quota is the real account: request headers are per
  // day, while its token header is per minute and cannot describe a day.
  const provider = budget.provider ? providerVigil(budget.provider) : null;
  if (provider) return provider;

  const calls = callVigil(budget);
  if (calls) return calls;

  if (!budget.enabled) {
    return {
      lit: null,
      tone: 'calm',
      statement: 'No shared demo budget is kept on this server.',
      note: 'Use your own key below.',
    };
  }

  // A budget is configured, but the provider reports it on a response.
  return {
    lit: null,
    tone: 'calm',
    statement: "The shared key's remaining requests appear after the first turn.",
    note: 'The provider reports them on the next model call.',
  };
}

interface DemoVigilProps {
  /** The budget read, so loading can hold its space instead of jumping. */
  read: SharedBudgetRead;
  theme: GameTheme;
  className?: string;
}

/**
 * How much of today's shared demo is left, told as a shelf of candles.
 *
 * One candle burns for each eighth of the remaining share, so the count and
 * the percentage always describe the same quantity. Spent candles burn down to
 * stubs rather than dimming in place, so the shelf empties by shape. The shelf
 * is decorative: the sentence below it is the accessible statement, and it is
 * the only thing announced, once, through a live region that exists before the
 * budget arrives.
 */
export const DemoVigil: React.FC<DemoVigilProps> = ({
  read,
  theme,
  className = '',
}) => {
  if (read.status === 'failed') return null;

  const loading = read.status === 'loading';
  const vigil = read.status === 'ready' ? readVigil(read.budget) : null;
  if (!loading && !vigil) return null;

  const lit = vigil?.lit ?? null;

  const toneClass = !vigil
    ? theme.text
    : vigil.tone === 'spent'
      ? theme.critical
      : vigil.tone === 'low'
        ? theme.accent
        : theme.text;

  return (
    <div
      data-testid="demo-vigil"
      className={`${className} ${loading ? 'min-h-[4.5rem]' : ''}`.trim()}
    >
      {lit !== null && (
        <div
          aria-hidden="true"
          data-testid="vigil-candles"
          data-lit={lit}
          className="mx-auto flex h-7 w-fit items-end justify-center gap-2.5"
        >
          {CANDLE_HEIGHTS.map((fullHeight, index) => {
            const burning = index < lit;
            return (
              <span
                key={index}
                className="flex w-1.5 flex-col items-center justify-end"
              >
                <span
                  className={`h-2.5 w-1 rounded-[50%_50%_46%_46%/62%_62%_38%_38%] ${
                    burning ? theme.vigilFlame : 'invisible'
                  }`}
                />
                <span
                  className={`w-1.5 rounded-t-[1px] ${theme.vigilWax} ${
                    burning ? '' : 'opacity-40'
                  }`}
                  style={{
                    height: `${burning ? fullHeight : Math.max(4, Math.round(fullHeight / 2))}px`,
                  }}
                />
              </span>
            );
          })}
        </div>
      )}

      {lit !== null && (
        <span
          aria-hidden="true"
          className={`mx-auto mt-1 block h-px w-44 ${theme.rule} opacity-60 [mask-image:linear-gradient(to_right,transparent,black_14%,black_86%,transparent)]`}
        />
      )}

      <div
        role="status"
        aria-live="polite"
        aria-atomic="true"
        data-testid="vigil-status"
        className="mt-2"
      >
        {vigil && (
          <>
            <p
              data-testid="vigil-statement"
              className={`mx-auto max-w-sm text-[13.5px] italic leading-snug sm:text-[15px] ${theme.display} ${toneClass}`}
            >
              {vigil.statement}
            </p>
            {vigil.note && (
              <p className={`mt-1 text-[11px] leading-relaxed ${theme.muted}`}>
                {vigil.note}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
};
