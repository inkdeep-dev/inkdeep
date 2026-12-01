import React, { useEffect, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { RepoLink } from '../RepoLink';
import { LanternBudget } from '../LanternBudget';
import { gameTheme } from '../../theme/gameTheme';
import { gameApi } from '../../utils/api';
import type { Budget } from '../../types/game';

/**
 * The title screen is the brand's front door, so it keeps the dark editorial
 * identity in both modes; only the committed art changes behind it.
 */
export const LandingScreen: React.FC = () => {
  const { gameMode, rateLimitedUntil, setCurrentScreen } = useGame();
  const [budget, setBudget] = useState<Budget | null>(null);
  const classes = gameTheme('fantasy');

  useEffect(() => {
    let cancelled = false;
    gameApi
      .getBudget()
      .then((next) => {
        if (!cancelled) setBudget(next);
      })
      .catch(() => {
        // The landing page stays usable when the budget endpoint is down.
        if (!cancelled) setBudget(null);
      });
    return () => {
      cancelled = true;
    };
  }, [rateLimitedUntil]);

  const tokenBudget = budget?.tokens;
  const showTokens = Boolean(
    tokenBudget?.enabled && tokenBudget.limit > 0 && tokenBudget.remaining !== null
  );
  const showCalls = Boolean(
    !showTokens && budget?.enabled && budget.remaining !== null
  );
  const serverRemaining =
    budget && budget.limit > 0 ? Math.max(0, budget.limit - budget.used) : null;
  const providerRemaining = budget?.provider?.remainingRequests ?? null;
  const providerBinding =
    providerRemaining !== null &&
    (serverRemaining === null || providerRemaining < serverRemaining);

  let callLine = '';
  if (budget && budget.remaining !== null) {
    const callWord = budget.remaining === 1 ? 'call' : 'calls';
    callLine =
      budget.remaining === 0
        ? 'The demo has used all its calls for today.'
        : `${budget.remaining} demo ${callWord} left today.`;
  }

  const callNote =
    providerBinding && serverRemaining === null
      ? "The model provider's shared, org-wide quota."
      : providerBinding
        ? "The model provider's shared, org-wide quota is lower right now."
        : 'Shared installation budget; resets at midnight UTC.';

  return (
    <div
      className={`relative isolate flex min-h-screen items-center justify-center ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="landing" mode={gameMode} />
      <div aria-hidden="true" className={`pointer-events-none fixed inset-0 -z-10 ${classes.scrim}`} />
      <div
        className={`relative z-10 mx-auto max-w-2xl space-y-10 px-6 py-16 text-center motion-reduce:animate-none animate-fade-in ${classes.text}`}
      >
        <div className="space-y-5">
          <p className={`text-[11px] font-medium uppercase tracking-[0.34em] ${classes.accent}`}>
            A Solo Text Adventure
          </p>
          <h1
            className={`text-6xl font-medium leading-none tracking-[0.14em] md:text-8xl ${classes.display}`}
          >
            INKDEEP
          </h1>
          <span aria-hidden="true" className={`mx-auto block h-px w-16 ${classes.rule}`} />
          <p className={`text-lg leading-snug md:text-xl ${classes.muted}`}>
            No two runs end the same way.
          </p>
          <p className={`mx-auto max-w-xl text-sm leading-relaxed md:text-base ${classes.muted}`}>
            A hero, a dungeon, and a dungeon master inventing it as you go.
          </p>
        </div>

        <div>
          <Button
            onClick={() => setCurrentScreen('setup')}
            className={`group/cta h-auto justify-center gap-3 rounded-sm border bg-transparent px-10 py-4 text-[12px] font-medium uppercase tracking-[0.18em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none ${classes.cta}`}
          >
            Enter the dungeon
            <span
              aria-hidden="true"
              className="transition-transform duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/cta:translate-x-0.5 group-focus-visible/cta:translate-x-1"
            >
              <ArrowRight strokeWidth={1.75} className="h-4 w-4" />
            </span>
          </Button>
        </div>

        {showTokens && tokenBudget ? (
          <LanternBudget tokens={tokenBudget} theme={classes} />
        ) : showCalls ? (
          <div aria-live="polite" className="space-y-1.5">
            <p
              data-testid="budget-indicator"
              className={`text-[11px] font-medium uppercase tracking-[0.18em] ${classes.accent}`}
            >
              {callLine}
            </p>
            <p
              data-testid="budget-note"
              className={`text-[11px] leading-relaxed ${classes.muted}`}
            >
              {callNote}
            </p>
          </div>
        ) : null}

        <RepoLink
          theme={classes}
          lead="Built in the open — source, docs, and contribution guide on"
          className="text-[11px]"
        />
      </div>
    </div>
  );
};
